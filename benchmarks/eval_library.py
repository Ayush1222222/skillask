"""Seeded distractor skills that pad the registry to N = 30, 300, 3,000 and 30,000.

    python benchmarks/eval_library.py [--sizes 30,300,3000,30000]     write and index the libraries

How a distractor is made
  A curated vocabulary of clusters (below) pairs real technologies with real engineering problems that
  occur with them. Technology x problem x working context gives one skill; name, description, triggers and
  body come from several phrasings of that combination. Nothing is sampled from the registry's text, and no
  evaluation prompt existed when this was written.

Strategies (after SkillRouter's Hard tier), in fixed blocks of 20 so that every N has the same mix
  same_tech         45%  a technology the registry covers, used for a problem it does not
  same_domain       45%  a field the registry covers, another technology and another problem
  over_generalized  10%  broad helpers that claim a whole technology or activity

Validity
  A distractor that does a real skill's job would make a correct route look wrong. BLOCKLIST (wording) and
  OWNED (technology and problem pairs) name, per real skill, what counts as doing its job; none of it is
  generated. OWNED was judged by hand against the descriptions of the real skills, never against scores.
  Each real skill's description and triggers match its own BLOCKLIST entry, which is tested.
  Negative triggers point at neighbouring synthetic problems, the way the registry's do.

Fairness
  The vocabulary, templates and mix were fixed before reading how the router scores or tokenises text. OWNED
  was added afterwards, for validity only. No system was run to tune any of it. `kind` is `distractor`; the router's index does not use that field.

Libraries are nested: the first N - 30 skills of one seeded sequence. Beyond a few thousand skills a
technology and problem pair returns with another working context, as happens in large shared libraries, so
part of the growth to 30,000 is closely related skills. They are templated text, not human-written. Many
descriptions differ only in the technology they name, above all the broad helpers, and some technology and
problem pairs are ones nobody would write a skill for.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import shutil
import sys
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import eval_common as common

SIZES = (30, 300, 3000, 30000)
LIBRARIES = common.RUNS / "eval_libraries"
BLOCK = ("same_tech",) * 9 + ("same_domain",) * 9 + ("over_generalized",) * 2
VARIANTS = 5  # how many times one technology and problem pair may appear, each with its own context


@dataclass(frozen=True)
class Problem:
    noun: str
    task: str
    symptom: str


@dataclass(frozen=True)
class Cluster:
    domain: str
    prep: str
    known: tuple[str, ...]  # technologies the registry's skills cover
    other: tuple[str, ...]
    files: tuple[str, ...]
    problems: tuple[Problem, ...]


@dataclass(frozen=True)
class Distractor:
    id: str
    name: str
    description: str
    triggers_positive: tuple[str, ...]
    triggers_negative: tuple[str, ...]
    file_signals: tuple[str, ...]
    body: str
    strategy: str
    domain: str
    tech: str
    problem: str | None  # None for broad helpers
    kind: str = "distractor"

    def listing(self) -> str:
        """The text Arm A would list, through the same code that builds it for the registry."""
        from bench_arms import RegistrySkill

        return RegistrySkill(self.id, self.kind, self.description, self.triggers_positive,
                             self.triggers_negative, (), self.body).listing()

    def markdown(self) -> str:
        def items(values: tuple[str, ...]) -> str:
            return "".join(f"\n  - {json.dumps(v, ensure_ascii=False)}" for v in values)

        # JSON strings are valid YAML, and writing them directly is far faster than a YAML dumper.
        return (f"---\nid: {self.id}\nname: {json.dumps(self.name, ensure_ascii=False)}\n"
                f"description: {json.dumps(self.description, ensure_ascii=False)}\nkind: {self.kind}\n"
                f"triggers_positive:{items(self.triggers_positive)}\ntriggers_negative:{items(self.triggers_negative)}\n"
                f"file_signals: {json.dumps(list(self.file_signals))}\nverification_rules: []\n---\n\n{self.body}\n")


def _cluster(domain: str, prep: str, known: str, other: str, files: str, problems: str) -> Cluster:
    rows = [Problem(*(part.strip() for part in line.split("|"))) for line in problems.strip().splitlines()]
    return Cluster(domain, prep, tuple(known.split(", ")), tuple(other.split(", ")), tuple(files.split()), tuple(rows))


# problem line: noun phrase | task as an instruction | how someone describes the symptom
CLUSTERS = (
    _cluster("frontend", "in", "React, Next.js, Vue, Svelte, TypeScript, JavaScript, Vite, Zod",
             "Angular, SolidJS, Nuxt, Remix, Astro, Ember, Qwik, Lit", "*.tsx *.vue *.svelte package.json", """
multi-step form state | keep answers when moving between form steps | going back a step wipes what the user typed
optimistic updates | show the change before the server confirms it | the row flickers back after saving
URL query state | keep filters and sorting in the address bar | sharing a filtered link opens the unfiltered view
drag and drop ordering | let people reorder items by dragging | dropped cards jump back to the old position
file upload progress | show progress and resume interrupted uploads | large uploads die at ninety percent
date and time zone display | show dates in the viewer's time zone | events appear one day early for some users
translation loading | load translated strings per locale | half the interface stays in English
right-to-left layouts | support Arabic and Hebrew reading direction | icons point the wrong way in Arabic
offline draft saving | keep unsent edits when the connection drops | people lose drafts on the train
undo and redo history | add undo and redo to the editor | undo skips two steps at a time
micro-frontend composition | split the interface between independently deployed teams | two teams ship clashing versions of one widget
feature flag rollout | show a feature to a share of users | the flag flips back during a visit
client-side route guards | keep people out of screens they may not open | a private screen flashes before the redirect
state store organisation | split global state into clear modules | nobody knows which store owns the cart
hydration mismatches | make server and client markup agree | the console warns that server markup differs
infinite scrolling feeds | load more entries as people scroll | scrolling up loses your place in the feed
"""),
    _cluster("frontend", "with", "React, Vue, Svelte, JavaScript, TypeScript, HTML, Next.js, CSS",
             "D3, Chart.js, Three.js, Leaflet, Mapbox, Highcharts, PixiJS, ECharts", "*.tsx *.js *.html package.json", """
time series charts | plot metrics over a chosen period | the chart draws a line across missing days
interactive map markers | cluster and filter pins on a map | ten thousand pins overlap at low zoom
canvas drawing tools | let users sketch and annotate on a canvas | strokes appear offset from the pointer
chart tooltips | show exact values on hover | the tooltip hides behind the legend
live data streaming views | append new points as they arrive | the live graph stops after an hour
print-ready reports | produce a printable version of the charts | graphs are cut in half when printed
geographic heat maps | colour regions by value | small regions vanish on the heat map
image export | download the current view as a picture | exported pictures come out blurry
axis and unit formatting | format axis ticks, currencies and units | the axis shows long decimal numbers
network graph layouts | arrange nodes and links legibly | the node graph turns into a hairball
zoom and pan gestures | support pinch zoom and panning | zooming on a trackpad jumps around
3D model viewers | load and light a product model in the browser | the model loads completely black
gantt timelines | draw tasks and dependencies on a timeline | dependent tasks overlap on the timeline
colour scales for data | pick categorical and sequential palettes | two series look nearly identical
large dataset sampling | thin out points without hiding spikes | the peaks vanish after downsampling
annotation layers | mark releases and incidents on a graph | labels drift when the range changes
"""),
    _cluster("styling", "in", "CSS, Tailwind, HTML, React, Vue, Svelte, Next.js, Vite",
             "Sass, Bootstrap, Material UI, Chakra UI, styled-components, Emotion, Panda CSS, UnoCSS", "*.css *.scss *.tsx", """
dark mode theming | add a dark theme that follows the system setting | a white flash shows before dark mode applies
design token sync | generate style variables from the design tool | the brand blue has six different hex values
print stylesheets | make pages print cleanly | the navigation bar prints on every sheet
z-index layering | order overlapping menus, dialogs and toasts | the dropdown opens underneath the banner
unused style removal | find and delete styles nobody uses | the stylesheet has grown to two megabytes
container-based sizing | size components by their container | the card breaks when placed in a sidebar
scroll-linked animation | animate elements as the reader scrolls | the scroll animation stutters on phones
email template markup | write markup that survives email clients | the newsletter falls apart in Outlook
web font loading | load custom fonts without layout jumps | the text jumps when the font arrives
utility class ordering | keep long class lists consistent | every diff reorders the class names
vendor prefix support | support older browser versions | the sticky header does nothing in old Safari
white-label theming | give each customer their own colours and logo | one client's colours leak into another client
style isolation | keep widget styles from leaking out | embedding our widget changes the host page fonts
icon sprite systems | serve icons from one consistent set | icons have three different stroke widths
grid masonry layouts | pack cards of uneven height | uneven cards leave big gaps
specificity conflicts | untangle rules that override each other | we keep adding important to win
"""),
    _cluster("product design", "for", "HTML, React, Vue, Svelte, Next.js, Tailwind, Stripe, GitHub",
             "Figma, Sketch, Framer, Webflow, Penpot, Storybook, Zeplin, Axure", "*.fig *.tsx *.mdx", """
usability test scripts | plan and run a round of usability sessions | five testers got lost at the same step
onboarding flow design | shorten the path to first value | new users quit on the second screen
empty state design | decide what a screen shows before there is data | a new account opens to a blank screen
design system governance | decide who approves component changes | every team forks the shared button
notification preferences | let people choose which alerts they get | users mute everything because of the noise
checkout flow simplification | remove needless steps from checkout | shoppers abandon the cart at the address step
information architecture | group and name sections of the product | nobody finds the billing settings
component handoff notes | record states and spacing for developers | developers guess the hover state every time
user journey mapping | map the steps and pain points of a customer | support and product disagree on what users go through
settings page structure | organise a growing list of preferences | the settings page has ninety switches
survey question design | write unbiased research questions | survey answers contradict what people do
prototype fidelity | choose how detailed a prototype should be | stakeholders argue about colours in the wireframe
permission prompt timing | ask for device permissions at the right moment | most people refuse the location prompt
cancellation flow design | make leaving clear and fair | customers email us because they cannot cancel
search results layout | arrange results, filters and sorting | people type the same search three times
component naming conventions | agree on names shared by design and code | design says pill and code says badge
"""),
    _cluster("backend", "in", "FastAPI, Flask, Express, Python, TypeScript, Go, OpenAPI, Zod",
             "Django, Spring Boot, Ruby on Rails, Laravel, NestJS, ASP.NET Core, Phoenix, Gin", "*.py *.ts *.go openapi.yaml", """
API versioning | introduce a second version without breaking clients | an old mobile app broke after our release
cursor pagination | page through large collections consistently | items repeat between page one and page two
webhook delivery | send events to customer endpoints | customers say they never received the event
file download streaming | stream big files to clients | exporting a large file eats all the memory
bulk operation endpoints | accept many changes in one request | the client sends a thousand separate calls
long-running job status | let clients follow a job until it finishes | the request times out before the report is ready
API deprecation | announce and remove old endpoints | nobody knows who still calls the old route
request localisation | return messages in the caller's language | error texts are always in English
multi-tenant data separation | keep each customer's records apart | one tenant can see another tenant's orders
partial updates | support changing only some fields | saving the profile blanks the phone number
search and filter parameters | design consistent filtering for collections | every endpoint filters in its own way
client SDK generation | generate client libraries from the contract | the published client lags behind the server
plugin architecture | let others extend the service safely | every customer wants a custom hook
domain event publishing | tell other services when something changes | the invoice service misses cancelled orders
graceful shutdown | finish open requests before stopping | deploys drop the requests in flight
money and currency handling | store and round amounts correctly | totals are off by one cent
"""),
    _cluster("backend", "with", "Redis, PostgreSQL, Python, Go, TypeScript, Express, FastAPI, Stripe",
             "Kafka, RabbitMQ, NATS, Celery, Temporal, Amazon SQS, Google Pub/Sub, Sidekiq", "*.py *.go docker-compose.yml", """
message ordering | process related messages in order | updates for one order arrive out of sequence
dead letter handling | park and inspect messages that keep failing | one bad message blocks the queue
consumer scaling | match worker numbers to queue depth | the queue grows every afternoon
delayed job scheduling | run work at a chosen future time | reminders go out an hour late
event schema evolution | change message formats safely | a new field crashed the older consumers
priority queues | let urgent work overtake the rest | password mails wait behind newsletters
outbox publishing | publish events in step with stored changes | the order is saved but no event goes out
workflow orchestration | coordinate a process across many steps | nobody knows which step an order is stuck in
queue depth forecasting | plan capacity for peak traffic | the sale weekend overwhelmed the workers
fan-out notifications | deliver one event to many subscribers | some subscribers get the message twice
saga compensation | undo earlier steps when a later one fails | the card is charged but the booking failed
large payload handling | move big attachments outside the message | the broker rejects big messages
event replay | reprocess past events into a new service | the new service starts without history
poison message triage | find why particular messages crash workers | workers restart in a loop on one message
broker upgrades | move to a new broker version | clients disconnect during the broker upgrade
payment event handling | process subscription and refund events | a refunded customer still has access
"""),
    _cluster("backend", "with", "React, TypeScript, JavaScript, Python, Go, FastAPI, Next.js, OpenAPI",
             "GraphQL, gRPC, Apollo, WebSockets, Socket.IO, tRPC, Protocol Buffers, Hasura", "*.graphql *.proto *.ts", """
schema stitching | combine several service schemas into one | two services define the same User type
real-time presence | show who is online right now | people show as online after closing the tab
connection reconnects | resume a dropped connection without gaps | messages go missing after a network switch
subscription filtering | send clients only the events they asked for | every client receives every event
query depth limits | stop deeply nested queries | one nested query took the server down
contract compatibility checks | detect breaking contract changes | renaming a field broke the mobile client
code generation setup | generate types and stubs from the schema | generated files are always out of date
bidirectional streaming | stream data in both directions | the stream stalls after a few minutes
collaborative editing | merge edits from several people | two people editing overwrite each other
field-level deprecation | retire fields without surprises | clients still read a field we want to drop
federated ownership | give each team its part of the schema | every schema change needs four approvals
persisted operations | accept only known operations in production | unknown queries keep hitting production
mock servers for contracts | let clients start before the server exists | the app team waits for our endpoint
binary payload encoding | choose a compact wire format | the payloads are far larger than expected
load balancing long connections | spread persistent connections over servers | one server holds most of the connections
nullable field policy | decide which fields may be missing | one missing value blanks the whole response
"""),
    _cluster("security", "for", "GitHub, Docker, Terraform, GitHub Actions, S3, nginx, Python, JavaScript",
             "Vault, Okta, Keycloak, AWS KMS, Snyk, Cloudflare, Auth0, Burp Suite", "*.yaml *.tf SECURITY.md", """
secret rotation | rotate keys on a schedule | the same key has been in use for four years
dependency vulnerability triage | decide which advisories matter | the scanner lists four hundred findings
threat modelling | map assets, attackers and mitigations | nobody can say what we are protecting against
penetration test follow-up | turn a pentest report into tracked fixes | last year's findings are still open
certificate renewal | renew TLS certificates automatically | the site went down when the certificate expired
bot and scraper blocking | slow down automated abuse | bots buy all the tickets in seconds
encryption key custody | decide who holds and can use keys | three people share the master key
software bill of materials | list every component we ship | a customer asks which libraries we include
security incident response | contain, investigate and report a breach | a laptop with customer data was stolen
employee access reviews | check who still needs access | former contractors still have accounts
single sign-on rollout | connect company accounts to every tool | people keep nine separate accounts
leaked credential cleanup | respond when a key is published | a key was pushed to a public repository
vulnerability disclosure policy | give researchers a way to report issues | a researcher tweeted the bug because nobody answered
audit trail retention | keep tamper-evident activity records | the auditor wants a year of admin activity
data deletion requests | erase a person's data on request | a user asks us to delete everything
firewall rule tuning | adjust filtering rules without blocking customers | the firewall blocks our own office
"""),
    _cluster("databases", "in", "PostgreSQL, MySQL, Prisma, SQL, Redis, Python, TypeScript, Go",
             "MongoDB, SQL Server, Oracle, CockroachDB, Cassandra, DynamoDB, MariaDB, SQLite", "*.sql schema.prisma *.db", """
point-in-time recovery | restore the database to a moment before a mistake | someone deleted a customer an hour ago
connection pool sizing | choose pool limits for the workload | the server refuses new connections at peak
replica lag | keep read replicas close to the primary | a new record is missing on the replica
table partitioning | split a huge table by date or tenant | the events table passed two billion rows
soft deletes | hide records without removing them | deleted projects still count towards the quota
hierarchical data modelling | store trees of categories or folders | listing a folder's children needs many round trips
full-text search | search words inside long text columns | searching for plurals finds nothing
deadlock diagnosis | find transactions that block each other | two jobs block each other every night
storage bloat cleanup | reclaim space after heavy updates | the disk fills although the data is small
transaction isolation levels | pick the right isolation for concurrent writes | two buyers got the last seat
backup restore drills | prove that backups can be restored | we have never tried restoring a backup
seed data for development | give developers realistic sample records | the local database is always empty
row-level permissions | restrict which rows a role can read | analysts can read salary rows
failover between servers | promote a standby when the primary dies | the app stayed down after the primary failed
change history tables | record who changed what and when | nobody knows who changed the price
geospatial queries | find places near a location | the nearest shop shown is in another city
"""),
    _cluster("databases", "with", "Redis, PostgreSQL, Prisma, Python, TypeScript, Go, Docker, SQL",
             "Elasticsearch, OpenSearch, Neo4j, Meilisearch, ClickHouse, Pinecone, Typesense, TimescaleDB", "*.json *.yaml *.py", """
relevance ranking | order search results by usefulness | the exact match shows up on page three
autocomplete suggestions | suggest completions while typing | suggestions lag behind the keystrokes
synonym handling | treat related words as equal in search | searching sofa does not find couch
vector similarity search | find items close in meaning | similar products are not similar at all
leaderboards | rank players or sellers live | the ranking is wrong after midnight
time-based data retention | expire old measurements automatically | five years of sensor data fill the disk
faceted filtering | show counts per filter value | the counts do not match the results
cluster node replacement | swap a failing node without losing data | the cluster went red after a node died
typo tolerance | find results despite misspellings | one wrong letter gives zero results
relationship traversal | follow links between entities | finding friends of friends takes ages
memory fragmentation | bring memory use back under control | memory use is double the data size
multilingual search | handle several languages in one search | German compounds are never found
snapshot archiving | store and prune snapshots | snapshots cost more than the cluster
geo-distributed replicas | keep copies close to users | users in Asia wait a second for each search
aggregated rollups | precompute hourly and daily totals | a yearly chart reads every raw event
shard balancing | spread data evenly over nodes | one node holds most of the data
"""),
    _cluster("data engineering", "with", "Python, pandas, SQL, Parquet, PostgreSQL, S3, cron, MySQL",
             "Airflow, Spark, dbt, Dagster, Snowflake, BigQuery, Databricks, Flink", "*.sql *.ipynb dbt_project.yml *.py", """
data lineage tracking | show where each column comes from | nobody knows which report uses this column
warehouse cost control | find what drives the monthly bill | the warehouse bill doubled in a month
slowly changing dimensions | keep history of changing attributes | last year's sales moved to the new region
file layout and partition choice | choose file sizes and partitions | the folder has a million tiny files
change data capture | stream database changes to the warehouse | deletes never reach the warehouse
workflow scheduling dependencies | start each step when its inputs are ready | the report runs before the data lands
semantic metric definitions | define revenue and churn once | finance and sales report different revenue
personal data masking | hide personal fields from analysts | analysts can see full phone numbers
star schema modelling | design facts and dimensions | every report joins fourteen tables
late-arriving events | place delayed events in the right period | yesterday's totals keep changing
feature store setup | share model features between teams | training and serving compute a feature differently
notebook to production | turn an exploratory notebook into a scheduled job | the notebook only runs on one laptop
data sharing with partners | publish datasets to other companies | we still email spreadsheets to partners
sampling for analysis | take a representative sample | the sample misses all small customers
dataset cataloguing | make datasets findable and owned | there are nine tables called orders
memory limits on large frames | process data larger than memory | the process is killed on the big file
"""),
    _cluster("data engineering", "with", "Python, pandas, Docker, FastAPI, S3, Parquet, pydantic, Redis",
             "PyTorch, TensorFlow, scikit-learn, MLflow, Hugging Face, LangChain, Ray, XGBoost", "*.ipynb *.py requirements.txt", """
experiment tracking | record parameters and results of runs | nobody can reproduce last month's best model
model serving | serve predictions to other services | predictions take two seconds each
class imbalance | train on data with rare positives | the model predicts no fraud at all
training data labelling | organise labelling and reviewer agreement | two labellers disagree on half the images
model drift monitoring | notice when predictions get worse | accuracy fell since the summer
hyperparameter search | search settings within a compute budget | tuning took a week and gained nothing
GPU memory use | fit training into the available memory | training crashes with out of memory on the GPU
prompt evaluation sets | compare prompts on a fixed set of cases | a prompt tweak fixed one case and broke three
retrieval for chatbots | ground answers in company documents | the assistant invents policy details
feature leakage | detect information from the future in training | the validation score is too good to be true
model explanation | explain single predictions to users | a customer asks why the loan was refused
distributed training | train across several machines | adding a second machine made training slower
embedding generation | turn text or images into vectors | the vectors differ between two runs
model version rollback | return to an earlier model quickly | the new model is worse and we cannot go back
token cost control | lower the cost of language model calls | the language model bill tripled
time series forecasting | predict demand from history | the forecast misses every holiday
"""),
    _cluster("containers", "with", "Docker, Docker Compose, nginx, Alpine, Python, Go, GitHub, Terraform",
             "Kubernetes, Helm, Podman, Nomad, Istio, Argo CD, Traefik, OpenShift", "docker-compose.yml *.yaml Chart.yaml", """
service discovery | let services find each other by name | one service cannot resolve another by name
persistent volume handling | keep data across restarts | the uploads vanish after every restart
resource requests and limits | set memory and processor limits | pods get killed for using too much memory
rolling release strategy | replace instances gradually | half the users see the old version for an hour
health probe settings | tell the platform when an instance is ready | traffic arrives before the app is ready
private registry mirrors | host an internal mirror of public images | pulls fail with too many requests
local development environments | run the whole stack on a laptop | a new developer needs two days to get running
autoscaling policies | add instances when load rises | scaling starts after the peak has passed
network policies | limit which services can talk to each other | any service can reach the payment service
node maintenance | drain and update nodes safely | an update restarted everything at once
ingress routing | route hosts and paths to services | the second domain shows the wrong app
sidecar patterns | add helpers next to the main process | the helper process outlives the main one
multi-architecture publishing | publish for ARM and x86 | the app will not start on the new ARM laptops
configuration injection | supply settings per environment | staging started with production settings
namespace organisation | separate teams and environments | two teams deleted each other's services
disk space cleanup | remove unused volumes and old artefacts | the build server runs out of disk weekly
"""),
    _cluster("cloud infrastructure", "with", "Terraform, S3, nginx, Docker, PostgreSQL, Python, GitHub Actions, Redis",
             "AWS, Azure, Google Cloud, Pulumi, CloudFormation, Ansible, DigitalOcean, OpenStack", "*.tf *.yaml *.yml", """
cost allocation tags | assign cloud spend to teams | nobody can say which team spends the money
disaster recovery planning | prepare to run from a second region | we have no plan if the region goes down
private networking | connect services without the public internet | the database is reachable from anywhere
DNS cutover | move a domain to new servers | some visitors still reach the old server
importing existing resources | bring hand-made resources under code | half the setup was clicked together by hand
idle resource cleanup | find and stop unused servers | test servers run all weekend
quota and limit tracking | notice provider limits before they bite | we could not start more servers on launch day
serverless cold starts | shorten the first response of idle functions | the first request each morning is very slow
storage lifecycle rules | move old files to cheaper storage | we pay full price for ten-year-old files
environment parity | keep staging close to production | it works in staging and breaks in production
account structure | split accounts by team and environment | interns share an account with production
static site hosting | host a static site with a custom domain | the bare domain shows an error page
VPN and office access | give staff private access to services | remote staff cannot reach the internal wiki
server patching | keep operating systems up to date | some servers have not been patched since spring
reserved capacity planning | commit to capacity for a discount | we pay on-demand prices for steady load
infrastructure cost estimates | estimate the price of a change beforehand | a small change added a thousand a month
"""),
    _cluster("ci and delivery", "with", "GitHub, Docker, GitHub Actions, Terraform, Python, TypeScript, Go, Bash",
             "GitLab, Jenkins, CircleCI, Buildkite, Azure DevOps, TeamCity, Bazel, Spinnaker", ".gitlab-ci.yml Jenkinsfile *.yml", """
self-hosted runner fleets | run and scale our own build machines | builds queue for half an hour at noon
canary deployments | release to a small group first | a bad release reached everyone at once
preview environments | give each change its own temporary site | reviewers cannot try a change before merging
deployment approvals | require sign-off before production | anyone can deploy on a Friday night
rollback automation | go back to the last good release | undoing a bad deploy takes an hour
build artefact retention | decide which build outputs to keep | old build outputs fill the storage
affected-project detection | build only what a change touches | a typo fix rebuilds all forty packages
release calendars | coordinate releases between teams | two teams released conflicting changes together
deployment notifications | tell people what was released | support hears about releases from customers
compute minute budgeting | cut spending on build minutes | we used the monthly minutes in ten days
package publishing | publish packages to a registry | the published package is missing files
mobile app signing | sign and submit app builds | the store rejects the signed build
merge queues | keep the main branch green under many merges | two green changes break main together
nightly long-running suites | run slow checks outside working hours | nobody looks at the nightly results
deployment frequency reporting | measure lead time and release rate | management asks how often we ship
build reproducibility | get the same output from the same source | two builds of one version differ
"""),
    _cluster("version control", "with", "Git, GitHub, GitHub Actions, Bash, Python, Markdown, TypeScript, Terraform",
             "GitLab, Bitbucket, Gerrit, Perforce, Mercurial, Sapling, Jira, Linear", ".gitattributes CODEOWNERS *.md", """
large binary storage | keep big assets out of normal history | cloning the repository takes an hour
monorepo structure | place many projects in one repository | nobody knows where shared code belongs
submodule replacement | get rid of nested repositories | a fresh clone is missing half the code
code ownership rules | decide who must review which folder | changes to billing get merged unseen
branching model choice | pick a branching approach for the team | release branches live for months
issue triage automation | label and route incoming issues | three hundred issues have no owner
review turnaround | shorten the wait for reviews | changes wait four days for a review
repository access levels | set who can push and administer | everyone is an administrator
stale branch cleanup | remove abandoned branches | there are nine hundred old branches
fork synchronisation | keep a fork close to its source | our fork is two years behind
line ending settings | stop line endings changing between systems | every file shows as changed on Windows
template repositories | start new projects from a standard base | each new service starts from a copy
contributor onboarding | help first-time contributors succeed | outside contributors give up at the setup
sprint planning boards | link work items with code changes | the board never matches reality
repository archiving | retire repositories nobody maintains | people still find the abandoned library
sparse checkouts | check out only part of a large repository | designers download the whole source tree
"""),
    _cluster("shell and terminal", "with", "Bash, Git, Python, Go, Docker, PostgreSQL, GitHub, Redis",
             "PowerShell, Zsh, Fish, tmux, Vim, Neovim, Nushell, Emacs", "*.sh *.ps1 .zshrc", """
prompt customisation | show branch and environment in the prompt | the prompt takes a second to appear
tab completion | complete names and options with tab | tab lists files instead of options
dotfile management | keep settings the same on all machines | each laptop has different settings
startup time | make a new terminal open quickly | opening a terminal takes four seconds
history search | find earlier commands quickly | yesterday's command is gone from history
key bindings | set shortcuts for frequent actions | a shortcut clashes with the terminal
session persistence | keep work running after disconnecting | closing the laptop kills the long task
remote machine access | connect to servers through a jump host | connecting needs three hops every time
colour and theme setup | set readable terminal colours | the file listing is unreadable on a light background
log file viewing | follow and filter log files | scrolling through the log takes forever
text column processing | cut, join and sum columns of text | the third column shifts on some lines
scheduled reminders | run a small task every morning | the morning task never fires on weekends
file synchronisation | copy folders between machines | the copy skips hidden files
process monitoring | see what uses processor and memory | the fan spins and nobody knows why
path and version switching | switch between language versions | the wrong version starts in new windows
editor integration | open results directly in the editor | clicking a path does not open the file
"""),
    _cluster("shell and terminal", "for", "Python, Go, TypeScript, click, argparse, Bash, GitHub, JavaScript",
             "Rust, Homebrew, Scoop, Ratatui, Textual, Cobra, Electron, Tauri", "Cargo.toml pyproject.toml *.rb", """
full-screen terminal interfaces | build panels and lists inside the terminal | the panels break when the window shrinks
installer packaging | ship an installer people can double-click | users need five steps to install it
automatic updates | deliver new versions to installed copies | most people run a version from last year
binary signing | sign downloads so systems trust them | the system says the developer is unknown
offline licence checks | check licences without a connection | paying users get locked out on planes
usage telemetry with consent | learn how the tool is used | we have no idea which features matter
cross-compiling binaries | build for three systems from one machine | the Linux build fails on older systems
plugin discovery | find and load third-party extensions | installed extensions do not show up
settings file precedence | combine user, project and system settings | the project setting is ignored
desktop notifications | alert the user when work finishes | the notification never appears on Windows
tray and menu bar apps | run quietly in the background | the tray icon disappears after sleep
crash report collection | collect crash details from users | people report crashes without any details
clipboard access | copy results to the clipboard | copied text loses its line breaks
download size reduction | make the shipped binary smaller | a simple tool is ninety megabytes
single binary distribution | ship one file with no dependencies | users must install a runtime first
local database storage | store user data on the device | an update erased the saved projects
"""),
    _cluster("python", "in", "Python, FastAPI, Flask, pandas, pydantic, click, pytest, argparse",
             "Django, Celery, NumPy, Poetry, uv, Jupyter, SQLAlchemy, Pyramid", "*.py pyproject.toml", """
dependency lock files | pin exact versions for every machine | it installs fine for me and fails for you
virtual environment setup | isolate project packages | installing one project breaks another
package publishing to PyPI | publish a library others can install | the uploaded package has no modules
native extension speedups | move a hot loop to compiled code | the inner loop is a hundred times too slow
settings management | read settings from files and environment | the wrong settings load in staging
memory leak hunting | find objects that are never released | memory climbs until the process dies
version upgrades | move to a newer interpreter version | a library fails on the new interpreter
command registration through entry points | expose functions as installed commands | the command is not found after installing
date arithmetic | compute with dates and time zones | the monthly run skips February
plugin loading | find and load extensions at start | the extension loads twice
serialisation formats | choose how objects are stored | old saved objects cannot be opened
processor-bound parallelism | use all processor cores | only one core is ever busy
import time reduction | make the program start faster | importing the package takes three seconds
decimal precision | avoid floating point surprises | point one plus point two is not point three
internationalised text handling | read and write any encoding | accented names turn into question marks
licence and metadata fields | fill in package metadata correctly | the package page shows no licence
"""),
    _cluster("typescript and javascript", "in", "TypeScript, JavaScript, Express, React, Vite, Zod, Vue, Svelte",
             "Node.js, Deno, Bun, webpack, ESLint, Turborepo, pnpm, esbuild", "package.json *.ts *.js", """
module format interop | mix ES modules and CommonJS | require of an ES module fails at start
workspace dependencies | link packages inside one repository | the app uses an old copy of our own package
lint rule rollout | introduce lint rules step by step | turning on one rule gives two thousand warnings
declaration file publishing | ship type declarations with a library | consumers see no types for our library
legacy browser support | compile for older browsers | the page is blank in an old browser
source map upload | map production errors to source lines | stack traces point at line one
code generation from schemas | generate models from a schema | the generated models drift from the schema
path alias resolution | use short import paths everywhere | the short import works in the editor only
worker threads | move heavy work off the main thread | the upload blocks everything else
stream processing | handle large files piece by piece | reading a huge file crashes the process
date library replacement | replace a heavy date library | the date library is bigger than our app
environment variable handling | load and check environment settings | a missing variable shows up as undefined
decorator usage | use decorators for metadata | the decorator runs in the wrong order
package publishing to npm | publish a package with several entry points | the published package cannot be imported
memory leak hunting | find listeners and closures that stay alive | memory climbs with every page visit
event emitter design | send events between modules | the same handler fires three times
"""),
    _cluster("testing", "with", "pytest, Python, TypeScript, React, FastAPI, GitHub Actions, Docker, Go",
             "Playwright, Cypress, Selenium, Jest, Vitest, JUnit, Appium, Robot Framework", "*.spec.ts *.test.ts playwright.config.ts", """
browser journey automation | automate a purchase from start to end | the checkout robot fails on slow days
visual comparison | catch unintended visual changes | a font change alters every screenshot
parallel execution | split the suite over several workers | the suite takes fifty minutes
test data generation | create realistic records for tests | all test customers have the same name
load testing | find how much traffic the service takes | we do not know how many users we can handle
mutation analysis | check whether tests notice broken logic | tests pass even with the logic removed
contract checks between services | verify that two services agree | the consumer broke after a producer release
test result reporting | publish readable results for the team | nobody reads the thousand-line output
device farm runs | run on many phones and browsers | it only fails on one phone model
test selection by change | run only what a change affects | a small change runs everything
manual test plans | plan exploratory testing for a release | testers click around without a plan
chaos experiments | break parts on purpose to see what happens | nobody knows what happens when a node dies
custom plugin development | extend the test runner | we repeat the same setup hook in ten projects
marker and tag governance | sort tests by speed and purpose | slow tests run in the quick suite
acceptance criteria writing | turn a story into checkable examples | the feature was built but not as meant
snapshot upkeep | keep stored snapshots meaningful | people update all snapshots without looking
"""),
    _cluster("observability", "with", "Python, Go, Docker, nginx, PostgreSQL, Terraform, FastAPI, Redis",
             "Prometheus, Grafana, Datadog, Sentry, New Relic, Elastic, PagerDuty, Loki", "*.yaml *.json", """
alert fatigue reduction | cut alerts nobody acts on | the phone rings forty times a night
service level objectives | set reliability targets | product and operations argue about uptime
on-call rotation design | share on-call duty fairly | the same person is always on call
incident postmortems | learn from an outage without blame | the same outage came back in a month
log storage cost | keep fewer logs for less money | log storage costs more than the servers
dashboard sprawl | merge and retire old dashboards | there are three hundred dashboards
uptime checks | check the service from outside | customers notice outages before we do
status page updates | tell customers about an outage | support answers the same outage question all day
capacity planning | predict when resources run out | the disk filled up on a holiday
runbook automation | automate the first response to an alert | every alert starts with the same five commands
error budget policy | decide when to stop feature work | nobody slows down after a bad month
label cardinality | keep the number of series manageable | the monitoring server runs out of memory
continuous profiling | see which functions burn processor time | processor use rose after the last release
anomaly detection thresholds | alert on unusual behaviour | the fixed threshold fires every Monday
business event monitoring | watch orders and payments | sales stopped for an hour and nobody saw it
alert routing | send alerts to the team that owns them | database alerts go to the web team
"""),
    _cluster("technical writing", "for", "OpenAPI, Markdown, MkDocs, GitHub, Python, TypeScript, Terraform, Docker",
             "Docusaurus, Sphinx, Confluence, Notion, GitBook, Starlight, AsciiDoc, Mermaid", "*.md *.mdx mkdocs.yml", """
documentation versioning | serve docs for several releases | readers land on docs for an old version
docs site search | make the docs searchable | searching the docs returns blog posts
diagram upkeep | keep diagrams next to the text | the diagram shows a service we removed
translation of docs | manage translated pages | the Japanese pages are a year old
decision records | record why a choice was made | nobody remembers why we picked this queue
glossary building | define terms once | three teams use tenant in three ways
style guide enforcement | apply a writing style automatically | every page has its own capitalisation
screenshot automation | regenerate screenshots after changes | the screenshots show the old menu
docs analytics | see which pages help readers | we do not know which pages anyone reads
broken link checking | find dead links | a dozen links lead nowhere
meeting notes | turn meeting talk into decisions and actions | decisions from the meeting got lost
knowledge base cleanup | archive outdated articles | the wiki has four answers to one question
support macro writing | write reusable support replies | every agent answers this differently
policy documents | write internal rules people can follow | nobody understands the travel policy
request for comments process | run a written proposal review | proposals sit without any decision
video walkthrough scripts | script a short product video | the demo video rambles for ten minutes
"""),
    _cluster("marketing content", "for", "HTML, Next.js, Markdown, Stripe, GitHub, React, S3, nginx",
             "WordPress, Shopify, HubSpot, Mailchimp, Contentful, Google Analytics, Sanity, Ghost", "*.md *.mdx *.html", """
search snippet metadata | write titles and descriptions for search results | search results show the wrong summary
email newsletter planning | plan a monthly newsletter | half the readers unsubscribed
customer case studies | turn a customer interview into a story | the case study reads like an advert
content calendars | plan posts for the quarter | we publish four posts and then nothing
brand voice guidelines | describe how the brand sounds | each writer sounds like another company
comparison pages | compare ourselves fairly with rivals | buyers ask how we differ from the rest
structured data markup | mark up products and events for search engines | our events never show in search
consent banners | ask for tracking consent properly | tracking starts before people agree
campaign link tagging | tag links so campaigns can be compared | all visits show up as direct
split testing | test two versions of a page | the test ended before it meant anything
content model design | structure entries and references for editors | editors paste layout into the text field
press kits | prepare logos, facts and quotes for journalists | journalists use our old logo
social media scheduling | prepare posts for several networks | the same post looks wrong on each network
redirect mapping | map old addresses to new ones | traffic fell after the site move
testimonial collection | ask customers for usable quotes | the quotes all say great product
sales battle cards | prepare answers to objections | sales loses deals on the same objection
"""),
    _cluster("mobile", "with", "React, TypeScript, JavaScript, Vue, Stripe, GitHub Actions, Go, OpenAPI",
             "React Native, Flutter, Swift, Kotlin, Expo, Ionic, Jetpack Compose, SwiftUI", "*.swift *.kt *.dart app.json", """
push notifications | send and handle push messages | notifications arrive on Android only
deep links | open the right screen from a link | the link opens the home screen
offline synchronisation | sync local changes when back online | two phones show different lists
app store listing | prepare store texts and screenshots | the store rejected our listing
battery use | lower background battery drain | the app is blamed for battery drain
in-app purchases | sell subscriptions inside the app | restored purchases do not unlock
biometric unlock | unlock with face or fingerprint | face unlock fails after an update
camera capture | take and crop photos | photos come out rotated
background location | track location while closed | tracking stops when the screen locks
tablet layouts | use the extra space on tablets | the tablet shows a stretched phone screen
app size reduction | make the download smaller | people skip the app because of its size
crash triage | group and rank crashes | crashes rose after the last version
gesture handling | combine swipes, taps and scrolling | swiping a row scrolls the page
forced upgrades | retire old app versions | old versions still call the old server
beta distribution | get test builds to testers | testers install the wrong build
native module bridging | call platform code from shared code | the native call returns nothing
"""),
    _cluster("web servers and networking", "with", "nginx, Docker, FastAPI, Express, Next.js, Go, Terraform, S3",
             "Apache, Caddy, HAProxy, Envoy, Varnish, Fastly, Kong, Tailscale", "nginx.conf *.conf *.yaml", """
reverse proxy setup | put a proxy in front of several apps | the app sees the proxy address for every visitor
HTTP/3 rollout | turn on newer protocol versions | some networks fall back to the old protocol
upload size settings | allow larger request bodies | files over one megabyte are refused
WebSocket proxying | pass long-lived connections through the proxy | the socket closes after one minute
path rewriting | serve apps under sub-paths | styles are missing when served under a sub-path
traffic mirroring | copy live traffic to a test system | we cannot try the new version with real traffic
access log analysis | learn from server access logs | we do not know which pages are requested
compression settings | compress responses sensibly | text files are sent uncompressed
maintenance pages | show a friendly page during maintenance | visitors see a gateway error during updates
geographic routing | send visitors to the nearest site | visitors in Brazil are sent to Frankfurt
load balancing methods | choose how requests are spread | one server gets most of the traffic
IPv6 support | serve visitors over IPv6 | some mobile networks cannot reach the site
custom error pages | show helpful pages for missing content | visitors get a bare white 404 page
virtual host setup | host several sites on one server | the wrong site answers on the new domain
connection draining | take a server out without cutting visitors off | taking out a server cuts open downloads
timeout tuning between layers | align time limits along the request path | the proxy gives up before the app does
"""),
    _cluster("analytics and reporting", "with", "SQL, Python, pandas, PostgreSQL, MySQL, React, Parquet, Stripe",
             "Tableau, Power BI, Looker, Metabase, Excel, Google Sheets, Superset, Mixpanel", "*.sql *.csv *.ipynb", """
cohort retention analysis | follow groups of users over time | we cannot tell if newer users stay longer
funnel analysis | measure where people drop out | many start the signup form and few finish
executive summaries of numbers | condense figures for management | the weekly deck has sixty charts
spreadsheet model cleanup | untangle a grown spreadsheet | one wrong cell changed the whole budget
year-over-year comparison | compare periods fairly | Easter moved and the comparison broke
customer segmentation | group customers by behaviour | every customer gets the same offer
report scheduling | send reports automatically | someone exports the report by hand each Monday
event naming plans | name tracked events consistently | the same click has three event names
revenue recognition reports | report recurring revenue correctly | annual plans show up as one big month
pivot tables | summarise records by several dimensions | the totals in the pivot do not add up
outlier investigation | explain unusual values | one order of a million skews the average
self-service reporting | let colleagues answer their own questions | the data team answers the same request daily
geographic sales reports | show sales by region | half the orders have no region
statistical significance | tell real effects from noise | a small difference is sold as a win
churn prediction lists | list customers likely to leave | customers leave without any warning
calculated field definitions | define derived figures once | margin is computed in four ways
"""),
    _cluster("media processing", "with", "Python, S3, Docker, FastAPI, JavaScript, Go, React, Redis",
             "FFmpeg, ImageMagick, Tesseract, Pillow, OpenCV, Cloudinary, WebRTC, Puppeteer", "*.py *.js", """
thumbnail generation | create previews in several sizes | portraits lose their heads in the preview
PDF generation | produce invoices as PDF files | the table splits in the middle of a row
text recognition in scans | read text from scanned pages | the scanner reads zero as the letter O
video transcoding | convert videos for the web | uploaded videos do not play on iPhones
audio normalisation | even out loudness between recordings | one episode is much louder than the rest
subtitle generation | create and time subtitles | the subtitles drift out of step
watermarking | mark images with a logo | the watermark covers the product
image format conversion | convert pictures to modern formats | transparent logos turn black
metadata stripping | remove location data from photos | photos reveal where they were taken
barcode and QR codes | create and read codes | the code does not scan when printed small
document text extraction | pull text out of office files | columns get mixed up in the extracted text
video call recording | record and store calls | the recording has no sound
duplicate image detection | find near-identical pictures | the gallery shows the same photo five times
page capture | take pictures of rendered pages | the capture misses content that loads late
speech transcription | turn recordings into text | the transcript mixes up the speakers
batch renaming of media | name files by date and content | thousands of files are called IMG
"""),
    _cluster("commerce backends", "with", "Stripe, Python, TypeScript, PostgreSQL, Next.js, Redis, Express, Go",
             "Shopify, PayPal, Adyen, Magento, WooCommerce, Square, Salesforce, Odoo", "*.py *.ts", """
subscription plan changes | handle upgrades and downgrades mid-month | customers are charged twice when they upgrade
tax calculation | charge the right tax per country | invoices to Norway show the wrong tax
inventory reservation | hold stock during checkout | we sold the last item three times
discount code rules | combine and limit vouchers | people stack five vouchers on one order
refund processing | handle full and partial refunds | partial refunds do not reach the books
invoice numbering | number invoices without gaps | the accountant found missing invoice numbers
shipping rate lookup | show delivery prices early | shipping costs surprise people at the end
order state modelling | define the states an order goes through | an order is both shipped and cancelled
payment dispute handling | answer chargebacks in time | we lose every chargeback
usage-based billing | charge for what customers consume | the usage on the invoice is disputed
product catalogue sync | keep products equal in two systems | the shop shows products we stopped selling
marketplace payouts | pay sellers their share | sellers ask where their money is
customer record merging | join double customer accounts | one customer has three accounts
price list management | keep prices per market and customer | the old price still shows in one market
abandoned cart reminders | remind people about open carts | reminders reach people who already bought
returns handling | process returned goods | returned items never go back into stock
"""),
    _cluster("programming languages", "in", "Python, Go, TypeScript, JavaScript, SQL, Bash, Vue, Express",
             "Java, C#, PHP, Kotlin, C++, Ruby, Scala, Elixir", "*.java *.cs *.go *.php", """
date and calendar arithmetic | compute deadlines and working days | the deadline falls on a public holiday
object mapping between layers | convert between internal and external models | a new field is lost between two layers
dependency injection setup | wire components together | every class creates its own database client
state machine modelling | model allowed transitions | an item jumps from draft to archived
unit conversion | convert between measurement units | miles and kilometres got mixed up
algorithm choice | pick a suitable algorithm for the data size | matching two lists takes all night
third-party library evaluation | choose between competing libraries | three libraries do the same thing
language version adoption | use features of a newer version | half the team writes the old style
interoperability with native code | call a C library | the program crashes inside the native library
rule engine design | keep business rules changeable | each price rule needs a release
scheduling algorithms | assign people to shifts | the plan gives one person three night shifts
file format parsing | read a binary or odd file format | the reader fails on files from the old device
random number use | generate random values properly | the same random code appears twice
data structure choice | choose suitable collections | looking up one entry walks the whole list
code sample writing | write short samples for teaching | the sample no longer runs
legacy language porting | move a program to another language | nobody can maintain the old program
"""),
)

REGISTRY_TECH = frozenset(t for c in CLUSTERS for t in c.known)

CONTEXTS = (  # phrase, what it changes, trigger fragment
    ("in a large monorepo", "many teams share one repository", "across our monorepo"),
    ("for a small team", "nobody can look after it full time", "with only three developers"),
    ("in a regulated environment", "every decision needs evidence for auditors", "and auditors will check it"),
    ("across several regions", "users and servers are far apart", "for users on three continents"),
    ("in a legacy codebase", "old parts cannot all change at once", "in a ten-year-old codebase"),
    ("for a high-traffic product", "small mistakes reach many users", "at our traffic levels"),
    ("during a vendor switch", "old and new systems run side by side", "while we change vendors"),
    ("in an air-gapped network", "nothing can be fetched from the internet", "without internet access"),
    ("for an open source project", "outside contributors depend on it", "for our open source project"),
    ("in a multi-tenant product", "customers must not affect each other", "for every tenant separately"),
    ("on a tight budget", "paid services need a reason", "without buying another service"),
    ("for a platform team", "other teams consume the result", "as a service for other teams"),
    ("after an acquisition", "two sets of conventions have to meet", "after merging two companies"),
    ("in an early-stage startup", "the product may change next month", "before our first customers"),
    ("for a public sector client", "procurement rules limit the options", "for a government client"),
    ("in an agency setting", "the work is handed over at the end", "for a client handover"),
    ("for embedded devices", "memory and bandwidth are scarce", "on small devices"),
    ("in a classroom setting", "learners need to follow each step", "for a course we teach"),
    ("for a hospital system", "outages have serious consequences", "for a hospital"),
    ("in an online shop", "seasonal peaks decide the year", "before the holiday season"),
)

DESCRIPTIONS = (
    "{Task} {prep} {tech}{ctx}. Use when {symptom}.",
    "Guidance on {noun} {prep} {tech}{ctx}, where {effect}. Also touches on {related}.",
    "Plan and carry out {noun} {prep} {tech}{ctx}. Helps teams {task} and check the result.",
    "{Noun} {prep} {tech}{ctx}: how to {task}, what usually goes wrong and how to verify it.",
    "Use this when you need to {task} {prep} {tech}{ctx}. Covers options, trade-offs and follow-up on {related}.",
    "Practical steps for {noun} {prep} {tech}{ctx}. Suited to cases where {symptom}.",
    "Helps {task} {prep} {tech}{ctx}, with attention to {related}.",
    "Review and improve {noun} {prep} {tech}{ctx}. Typical sign that it is needed: {symptom}.",
)
TRIGGERS = (
    "{task} {prep} {tech}", "{symptom}", "help with {noun} {prep} {tech}", "how should we handle {noun}",
    "{task} {frag}", "set up {noun} {prep} {tech}", "what is the best way to {task}", "review our {noun}",
    "{tech}: {symptom}", "we need to {task}", "improve {noun} {frag}", "can you {task} for us",
    "our approach to {noun} is not working", "compare options for {noun} {prep} {tech}",
)
NAMES = ("{tech} {noun}", "{noun} {prep} {tech}", "{tech}: {noun}")
BODIES = (
    "## When this applies\n{Symptom}, or the team wants to {task} {prep} {tech}{ctx}.\n\n"
    "## Steps\n1. Write down the current behaviour and who is affected.\n2. List the {tech} features that touch {noun}.\n"
    "3. Pick the smallest change that lets you {task}.\n4. Try it on one real case before rolling it out.\n\n"
    "## Check\n- The original problem no longer occurs.\n- Someone else can explain how {noun} works now.\n- {Related} still works as before.",
    "## Goal\n{Task} {prep} {tech}{ctx}, knowing that {effect}.\n\n## Approach\n- Start from a concrete example: {symptom}.\n"
    "- Agree what good {noun} looks like before changing anything.\n- Change one thing at a time and keep the old path until the new one is proven.\n\n"
    "## Watch out\n- {Related} is often affected as well.\n- Do not add a tool when a setting is enough.\n- Record the decision and its owner.",
)

GENERAL_ROLES = (  # name, description, triggers
    ("{x} Helper", "Helps with anything related to {x}: questions, changes, problems and ideas.",
     "help me with {x}|something is wrong with {x}|improve our {x} setup|explain {x} to me|where do I start with {x}|make {x} work"),
    ("{x} Expert", "Expert advice on {x} for any task, from first steps to advanced use and best practices.",
     "ask an expert about {x}|best practices for {x}|is this the right way to use {x}|advanced {x} tips|check my {x} work|how does {x} work"),
    ("{x} Toolkit", "A complete toolkit for {x}. Use it to create, fix, review and extend whatever you are building.",
     "build something with {x}|fix my {x} problem|review this {x} work|extend our {x} project|create a new {x} project|clean up the {x} parts"),
    ("General {x} Assistant", "General assistant for day-to-day {x} work, whatever the size of the request.",
     "a quick question about {x}|do this {x} task for me|I am stuck with {x}|update the {x} code|finish this {x} work|change how {x} behaves"),
    ("{x} Best Practices", "Applies widely accepted best practices to all {x} work, in new and existing projects.",
     "follow {x} conventions|what is recommended for {x}|bring our {x} up to standard|avoid common {x} mistakes|do this properly in {x}|modernise our {x}"),
    ("{x} Troubleshooter", "Finds and solves problems of every kind in {x} projects.",
     "{x} is not working|debug this {x} issue|strange behaviour in {x}|why does {x} fail|{x} stopped working yesterday|find the problem in our {x}"),
)
GENERAL_ACTIVITIES = (
    "Web Development", "Frontend Work", "Backend Work", "Full-Stack Projects", "Mobile Apps", "Databases", "Data Work",
    "Machine Learning", "Cloud Services", "DevOps", "Automation", "Scripting", "Security", "Testing", "Quality Assurance",
    "Performance", "Software Architecture", "Code Quality", "Documentation", "Technical Content", "Content Creation",
    "Marketing", "Product Design", "User Experience", "Project Setup", "Team Workflow", "Open Source", "Server Administration",
    "Networking", "Analytics", "Reporting", "Integrations", "APIs", "Microservices", "Deployment", "Releases", "Monitoring",
    "Version Control", "Developer Tooling", "Command Line Work", "Styling", "Web Pages", "Forms", "Search", "Messaging",
)

_DB = r"sql|postgres\w*|mysql|sqlite|mariadb|oracle|database|prisma|orm|dynamodb|mongodb|warehouse"
_PY = r"python|django|flask|fastapi|pandas|numpy|celery|pydantic|pytest|jupyter|pyramid|sqlalchemy|asyncio"
# Per real skill: (technology pattern or None for any, problem pattern). A distractor whose positive text
# matches both would do that skill's job. Patterns run on lower-cased text and start at a word boundary.
BLOCKLIST: dict[str, tuple[tuple[str | None, str], ...]] = {
    "accessibility-audit": ((None, r"accessib|a11y|wcag|screen reader|keyboard (access|nav|support)|colou?r contrast|contrast fail|aria\b|focus (trap|order|ring)"),),
    "backend-api-hardening": ((None, r"harden|login|log in\b|signup|sign up|jwt|cors\b|csrf|input validation|validate input|rate limit|security headers?|store (user )?passwords?|session (token|cookie|secur)|untrusted"),
                              (r"fastapi|flask|express|django|api\b|apis\b|endpoint|route", r"authenti|authoriz|secur|attack|vulnerab")),
    "bash-script-safety": ((r"bash|shell|sh\b|zsh|cron", r"quot(e|ing)|(shell|bash|deploy|backup|cron) (script|job)s?\b|stop on error|wrong files|unset variable"),),
    "caching-strategy": ((None, r"cach(e|es|ed|ing)\b|cache-control|memoi|stale data"),),
    "cli-tool-design": ((None, r"command[- ]line (tool|interface|app|program|argument)|cli (design|tool|argument)|subcommand|exit code|help text|argument parsing|pipeable"), (r"click\b|argparse", r"settings file precedence")),
    "data-pipeline-quality": ((None, r"etl\b|idempot|duplicate (row|record)|csv (import|file)|import (this |a )?csv|validate (incoming|record)|reconcil|row counts?|safe to rerun|data quality|late.arriving|clean and transform|batch (job|load)"),),
    "db-migration-safety": ((_DB + r"|alembic|schema|table|column", r"migrat|without downtime|zero.downtime|alter table|(add|rename|drop|remove) (a |the )?columns?|backfill|lock the table"),),
    "dockerfile-hardening": ((r"docker|container|image|podman", r"dockerfile|containeri[sz]|image size|smaller images?|shrink|multi-stage|as root|build layers?|secure.*images?|run the whole stack"),),
    "error-handling-observability": ((None, r"swallow|structured logging|(retry|retries|retrying)\b|backoff|(distributed|request) tracing|set up tracing|exception handling|error handling|circuit breaker|log(ging)? format"),),
    "frontend-deslop": ((None, r"landing page|hero section|redesign|restyl|dashboard (layout|design)|design a dashboard|machine-generated|look (less )?generic|visual (design|polish)|style (this|the) component|settings (screen|page)|dark (mode|theme)|empty state|mockup into|ai-made"),),
    "git-commit-hygiene": ((None, r"commit messages?|reviewable commits|logical commits|split .*commits|pull request descriptions?|(branch|commit) history|history cleanup|rebas|wrong branch|changelog|squash|merge conflict|undo .{0,20}commit"),),
    "github-actions-ci": ((r"github", r"set up (ci|continuous integration)|ci (workflow|pipeline)|pinned? actions|workflow (permission|file|fail|definition)|release (workflow|pipeline)|build matrix|with caching|test against several|token permissions|author.*workflows|(tests|checks) on (every|each) pull|affected-project|package publishing"),),
    "landing-copy-deslop": ((None, r"headline|hero text|marketing copy|product copy|call to action|calls to action|feature descriptions?|launch announcement|tagline|announcement|buzzword|homepage (copy|text)"),),
    "python-async-correctness": ((_PY + r"|aiohttp|trio", r"event loop|coroutine|async code|async await|concurren|background tasks?|awaited|asyncio code|unbounded|asyncio service|cancellation and timeouts|run at once"),
                                 (r"asyncio", r"graceful shutdown|processor-bound|memory leak")),
    "python-refactoring": ((_PY, r"refactor|restructur|god class|long function|duplicated logic|duplication|type hints|tangled|maintainab"),),
    "python-test-author": ((_PY, r"(write|focused|unit|regression|failing) (pytest )?tests?\b|coverage|should we test|flaky|fixtures?\b|parametri[sz]|mock (the|an|external)"),
                           (r"pytest", r"test data generation|custom plugin|snapshot upkeep|mutation analysis")),
    "react-perf-audit": ((r"react|next\.js|remix|preact", r"re-?render|slow rendering|render(ing)? (speed|performance)|bundle|largest contentful|web vitals|laggy|waterfall|freez|component so slow|large lists?|virtuali[sz]|memory leak|download size"),),
    "regex-safety": ((None, r"regex|regular expression|backtracking|redos\b"),),
    "sql-query-optimizer": ((_DB + r"|query|queries", r"slow (sql |database )?quer|quer(y|ies) (perform|tun|optimi[sz]|plan|speed)|speed up|explain (analyze|output)|execution plan|(which|missing|add an?|choose an?) index|n\+1|takes forever to run"),
                            (r"sql\b|postgres\w*|mysql|prisma|mariadb|oracle|sqlite|cockroachdb", r"aggregated rollups|hierarchical data|relationship traversal|deadlock")),
    "technical-docs-writer": ((None, r"readmes?\b|decision records|api (reference|doc)|how-to|getting started|architecture (note|doc)|user guide|developer documentation|setup instructions|write docs|write documentation|document this|markdown doc|write a runbook|docstring"),),
    "terraform-review": ((r"terraform|opentofu", r"review (this |the |and write )?(terraform|plan)|plan output|state (lock|safety|file)|remote state|least privilege|iam\b|module design|write a module|wants? to replace|import(ing)? existing|security group|destructive|private networking|storage lifecycle|encryption key"),),
    "typescript-strictness": ((r"typescript|ts\b|zod", r"strict mode|any types?\b|type errors?|compile errors?|unsafe cast|type safety|tsconfig|suppressed|nullable field|type this|this generic|discriminated union|ts-ignore"),),
}

# Technology and problem pairs whose wording passes the patterns but which the real skill's description still
# covers: (technologies or None for any, domains or None for any, problem nouns or None for all).
_SHOWN = "search results layout|grid masonry layouts|custom error pages|maintenance pages|tablet layouts|" \
         "checkout flow simplification|onboarding flow design|container-based sizing|scroll-linked animation"
OWNED: dict[str, tuple[tuple[str | None, str | None, str | None], ...]] = {
    "backend-api-hardening": ((None, None, "multi-tenant data separation|query depth limits|persisted operations"),),
    "bash-script-safety": (("Bash|cron", None, "file synchronisation|scheduled reminders|text column processing|installer packaging|"
                                         "automatic updates|settings file precedence"),
                           ("Bash", "ci and delivery|programming languages", None)),
    "cli-tool-design": (("click|argparse", "shell and terminal", None), (None, None, "command registration through entry points")),
    "data-pipeline-quality": (("cron", "data engineering", None), (None, None, "workflow scheduling dependencies|notebook to production")),
    "db-migration-safety": ((None, None, "table partitioning"),),
    "dockerfile-hardening": (("Docker|Docker Compose|Alpine|Podman", "containers", None),),
    "error-handling-observability": ((None, None, "dead letter handling|poison message triage|source map upload|business event monitoring|"
                                      "label cardinality|crash report collection|crash triage"),),
    "frontend-deslop": ((None, None, _SHOWN),),
    "github-actions-ci": (("GitHub Actions", None, None), ("GitHub", "ci and delivery", None)),
    "landing-copy-deslop": ((None, None, "comparison pages|app store listing|customer case studies|search snippet metadata|brand voice guidelines"),),
    "python-refactoring": (("Python|FastAPI|Flask|Django", None, "dependency injection setup"),),
    "python-test-author": (("pytest|Python|FastAPI|Flask", "testing", None),),
    "react-perf-audit": (("React|Next.js|Remix|React Native", None, "infinite scrolling feeds|web font loading|app size reduction"),),
    "sql-query-optimizer": ((None, None, "hierarchical data modelling"),),
    "technical-docs-writer": ((None, None, "diagram upkeep|code sample writing|contributor onboarding"),),
    "terraform-review": (("Terraform", "security|cloud infrastructure|web servers and networking|containers|ci and delivery|observability", None),),
    "typescript-strictness": (("TypeScript|Zod", None, "path alias resolution|declaration file publishing|code generation from schemas"),),
}


def _listed(options: str | None, value: str) -> bool:
    return options is None or value in options.split("|")


def owned_by(tech: str, domain: str, noun: str) -> list[str]:
    return [skill for skill, rules in OWNED.items()
            if any(_listed(t, tech) and _listed(d, domain) and _listed(n, noun) for t, d, n in rules)]


_COMPILED = {skill: tuple((t and re.compile(rf"\b(?:{t})"), re.compile(rf"\b(?:{p})")) for t, p in rules)
             for skill, rules in BLOCKLIST.items()}


def blocked_by(text: str) -> list[str]:
    """Real skills whose job this positive text (name, description, positive triggers) describes."""
    text = text.lower()
    return [skill for skill, rules in _COMPILED.items()
            if any((t is None or t.search(text)) and p.search(text) for t, p in rules)]


def positive_text(skill) -> str:
    return "\n".join((skill.name, skill.description, *skill.triggers_positive))


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("'", "")).strip("-")


def _specific(rng: random.Random, strategy: str, cluster: Cluster, tech: str, problem: Problem,
              context: tuple[str, str, str] | None) -> Distractor:
    related = rng.choice([p for p in cluster.problems if p is not problem and not owned_by(tech, cluster.domain, p.noun)] or [problem])
    others = rng.sample([p for p in cluster.problems if p not in (problem, related)], 2)
    phrase, effect, frag = context or ("", "defaults rarely fit", "in our project")
    fields = {"tech": tech, "prep": cluster.prep, "noun": problem.noun, "task": problem.task, "symptom": problem.symptom,
              "ctx": f" {phrase}" if phrase else "", "effect": effect, "frag": frag, "related": related.noun}
    fields |= {"Noun": _cap(problem.noun), "Task": _cap(problem.task), "Symptom": _cap(problem.symptom), "Related": _cap(related.noun)}
    # The first two phrasings carry the task and the symptom; the rest vary.
    triggers = [TRIGGERS[0], TRIGGERS[1], *rng.sample(TRIGGERS[2:], rng.randint(4, 6))]
    if context and not any("{frag}" in t for t in triggers):
        triggers[-1] = TRIGGERS[4]
    name = _cap(rng.choice(NAMES).format(**fields) + fields["ctx"])
    return Distractor(
        id=slug(f"{tech} {problem.noun}{fields['ctx']}"), name=name,
        description=rng.choice(DESCRIPTIONS).format(**fields),
        triggers_positive=tuple(t.format(**fields) for t in triggers),
        triggers_negative=tuple(f"Do NOT route here if the task is {p.noun} (that is separate {cluster.domain} work)." for p in others),
        file_signals=cluster.files, body=rng.choice(BODIES).format(**fields),
        strategy=strategy, domain=cluster.domain, tech=tech, problem=problem.noun)


def _specific_stream(strategy: str) -> Iterator[Distractor]:
    rng = random.Random(f"{common.SEED}:{strategy}")
    combos = [(c, t, p) for c in CLUSTERS for t in (c.known if strategy == "same_tech" else c.other)
              for p in c.problems if not owned_by(t, c.domain, p.noun)]
    contexts = {}
    for cluster, tech, problem in combos:
        # One plain version and several contexts, in random order, so every pass has the same make-up.
        choice = [None, *rng.sample(CONTEXTS, VARIANTS - 1)]
        rng.shuffle(choice)
        contexts[cluster.domain, cluster.known, tech, problem] = choice
    for turn in range(VARIANTS):
        rng.shuffle(combos)
        for cluster, tech, problem in combos:
            yield _specific(rng, strategy, cluster, tech, problem, contexts[cluster.domain, cluster.known, tech, problem][turn])


def _general_stream() -> Iterator[Distractor]:
    rng = random.Random(f"{common.SEED}:over_generalized")
    techs = sorted({(t, c.domain, c.files) for c in CLUSTERS for t in (*c.known, *c.other)}, key=lambda x: x[:2])
    first = {}
    for tech, domain, files in techs:
        first.setdefault(tech, (domain, files))
    subjects = [(t, d, f) for t, (d, f) in first.items()] + [(a, "general", ()) for a in GENERAL_ACTIVITIES]
    combos = [(s, r, c) for s in subjects for r in GENERAL_ROLES for c in (None, *CONTEXTS)]
    # Broad helpers without a context are the most natural, so each subject and role gets few contexts.
    rng.shuffle(combos)
    for (subject, domain, files), (name, description, triggers), context in combos:
        phrase = f" {context[0]}" if context else ""
        yield Distractor(
            id=slug(name.format(x=subject) + phrase), name=name.format(x=subject) + phrase,
            description=description.format(x=subject)
            + (f" Made for work {context[0]}, where {context[1]}." if context else ""),
            triggers_positive=tuple(t.format(x=subject) for t in triggers.split("|"))
            + ((f"{subject} work {context[2]}",) if context else ()),
            triggers_negative=(f"Do NOT route here if the request has nothing to do with {subject}.",
                               "Do NOT route here if a more specific skill covers the job."),
            file_signals=files,
            body=f"## Scope\nAny request that involves {subject}{phrase}, large or small.\n\n## Approach\n"
                 "1. Read the request and the files it mentions.\n2. Ask what the result should look like if that is unclear.\n"
                 f"3. Follow the conventions already used for {subject} in the project.\n4. Make the change and try it once.\n\n"
                 "## Check\n- The request is fully answered.\n- Nothing unrelated was changed.",
            strategy="over_generalized", domain=domain, tech=subject, problem=None)


@lru_cache(maxsize=2)
def generate(count: int, reserved: frozenset[str] = frozenset()) -> tuple[Distractor, ...]:
    """The first `count` distractors of the one seeded sequence. `reserved` are the registry's ids."""
    streams = {"same_tech": _specific_stream("same_tech"), "same_domain": _specific_stream("same_domain"),
               "over_generalized": _general_stream()}
    ids, descriptions = set(reserved), set()
    order = random.Random(f"{common.SEED}:order")
    found: list[Distractor] = []
    while len(found) < count:
        block = list(BLOCK)
        order.shuffle(block)
        for strategy in block:
            for skill in streams[strategy]:
                key = " ".join(sorted(set(common.words(skill.description))))
                if skill.id not in ids and key not in descriptions and not blocked_by(positive_text(skill)):
                    ids.add(skill.id)
                    descriptions.add(key)
                    found.append(skill)
                    break
            else:
                raise RuntimeError(f"the {strategy} vocabulary ran out after {len(found)} skills")
    return tuple(found[:count])


# --- on disk -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Library:
    size: int
    registry: Path
    cache: Path
    distractors: tuple[Distractor, ...]
    index: dict


def build_key(size: int, registry: Path) -> str:
    """Changes with the registry, this generator, the router's code, the seed and the size."""
    parts = [str(size), str(common.SEED), common.sha256_file(Path(__file__)),
             *(f"{p.name}{common.sha256_file(p)}" for p in sorted(registry.glob("*.md"))),
             common.files_digest(common.tree_files(common.ROOT, "src/router"))]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def prepare(size: int, registry: Path = common.REGISTRY, root: Path = LIBRARIES, *, rebuild: bool = False) -> Library:
    """Write the N-skill library and its index unless a finished one with the same key exists."""
    from router import build_index

    real = sorted(registry.glob("*.md"))
    if size < len(real):
        raise ValueError(f"N = {size} is smaller than the registry ({len(real)})")
    home, key = root / f"n{size}", build_key(size, registry)
    skills, cache, marker, rows = home / "skills", home / "cache", home / "ready.json", home / "distractors.json"
    if not rebuild and marker.exists():
        ready = json.loads(marker.read_text(encoding="utf-8"))
        if ready["key"] == key:
            saved = json.loads(rows.read_text(encoding="utf-8"))
            return Library(size, skills, cache, tuple(Distractor(**{k: tuple(v) if isinstance(v, list) else v
                                                                    for k, v in row.items()}) for row in saved), ready["index"])
    distractors = generate(size - len(real), frozenset(p.stem for p in real))
    if home.exists():
        if home.resolve().parent != root.resolve():
            raise RuntimeError(f"refusing to delete {home}")
        shutil.rmtree(home)
    skills.mkdir(parents=True)
    cache.mkdir()
    for path in real:
        shutil.copy2(path, skills / path.name)
    for skill in distractors:
        (skills / f"{skill.id}.md").write_text(skill.markdown(), encoding="utf-8", newline="\n")
    index = build_index(skills, common.router_config(skills, cache, home / "logs"))
    if not (index["complete"] and index["persisted"] and index["skills"] == size):
        raise RuntimeError(f"index for N = {size} is incomplete: {index}")
    common.write_json_atomic(rows, [asdict(skill) for skill in distractors])
    common.write_json_atomic(marker, {"key": key, "index": index})  # written last: its presence means finished
    return Library(size, skills, cache, distractors, index)


def parse_sizes(text: str) -> tuple[int, ...]:
    return tuple(sorted({int(part) for part in text.split(",")}))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sizes", type=parse_sizes, default=SIZES)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()
    for size in args.sizes:
        start = time.perf_counter()
        library = prepare(size, rebuild=args.rebuild)
        print(f"N = {size}: {library.index} in {time.perf_counter() - start:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
