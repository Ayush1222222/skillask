---
id: backend-api-hardening
name: Backend API Hardening
description: Secure FastAPI, Flask or Express endpoints, especially authentication, sessions, tokens, CORS, input validation and error responses. Use when writing or reviewing server code that accepts untrusted requests.
kind: skill
triggers_positive:
  - add login and signup routes to the server
  - harden our REST API against attacks
  - implement JWT authentication in Express
  - review this route handler for security holes
  - store user passwords safely
  - fix the CORS setup on the backend
  - add rate limiting to the sign-in route
  - lock down who can access these endpoints
triggers_negative:
  - Do NOT route here if the task is making a slow SQL query faster (that is query optimisation).
  - Do NOT route here if the task is only about logging, metrics or retry behaviour (that is error handling and observability).
  - Do NOT route here if the work is a browser-side form with no server code (that is frontend UI work).
  - Do NOT route here if the task is cloud network or IAM configuration (that is Terraform review).
file_signals: ["requirements.txt", "pyproject.toml", "package.json", "*.py", "*.ts", "*.js"]
verification_rules:
  - id: hardcoded-secret
    type: regex
    pattern: |-
      \b(?:SECRET_KEY|JWT_SECRET(?:_KEY)?|API_SECRET|API_KEY|CLIENT_SECRET|DB_PASSWORD)\b\s*(?::\s*str\s*)?[:=]\s*["'](?!(?:test|dummy|fake|example|changeme-in-tests)\b|X-|[A-Z][A-Z0-9_]*["'])[^"'\n]{8,}["']
    files: ["*.py", "*.ts", "*.js"]
    message: Secret written into source. Read it from the environment and fail at startup if missing.
    severity: error
    bad_example: 'SECRET_KEY = "s3cr3t-signing-key-9f2a"'
    good_example: 'SECRET_KEY = os.environ["SECRET_KEY"]'
  - id: hardcoded-jwt-key
    type: regex
    pattern: |-
      \bjwt\.(?:sign|encode)\([^)\n]{0,160},\s*["'](?!(?:HS|RS|ES|PS)\d{3}["']|test|dummy|fake)[^"'\n]{3,}["']\s*[,)]
    files: ["*.py", "*.ts", "*.js"]
    message: JWT signed with a literal key. Load the key from the environment.
    severity: error
    bad_example: 'jwt.sign({ sub: id }, "mysecret", { expiresIn: "15m" })'
    good_example: 'jwt.encode(claims, settings.jwt_key, algorithm="HS256")'
  - id: secret-fallback
    type: regex
    pattern: |-
      (?:\bgetenv|\benviron\.get)\(\s*["']\w{0,40}(?:SECRET|SECRET_KEY|PASSWORD|API_KEY)["']\s*,\s*["'](?!test|dummy|fake)[^"'\n]+["']|\bprocess\.env\.\w{0,40}(?:SECRET|SECRET_KEY|PASSWORD|API_KEY)\s*(?:\|\||\?\?)\s*["'](?!test|dummy|fake)[^"'\n]+["']
    files: ["*.py", "*.ts", "*.js"]
    message: Fallback value for a secret is a secret in source. Require the variable and fail at startup.
    severity: error
    bad_example: 'key = os.getenv("SECRET_KEY", "your-secret-key")'
    good_example: 'key = os.getenv("SECRET_KEY")'
  - id: default-cors
    type: regex
    pattern: |-
      \bcors\(\s*\)
    files: ["*.ts", "*.js"]
    message: cors() with no options allows every origin. Pass the allowed origins.
    severity: warning
    bad_example: 'app.use(cors())'
    good_example: 'app.use(cors({ origin: allowedOrigins }))'
  - id: wildcard-cors
    type: regex
    pattern: |-
      allow_origins\s*=\s*\[\s*["']\*["']|\borigin\s*:\s*["']\*["']|Access-Control-Allow-Origin["']\s*[,:]\s*["']\*["']
    files: ["*.py", "*.ts", "*.js"]
    message: CORS open to every origin. List the exact origins that need access.
    severity: error
    bad_example: 'app.add_middleware(CORSMiddleware, allow_origins=["*"])'
    good_example: 'app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins)'
  - id: weak-password-hash
    type: regex
    flags: i
    pattern: |-
      \b(?:md5|sha1|sha256|sha512)\s*\(\s*(?:[\w.]{0,40}(?:password|passwd|pwd)\b)|createHash\(\s*["'](?:md5|sha1|sha256|sha512)["']\s*\)\s*\.update\(\s*[\w.]{0,40}(?:password|passwd|pwd)\b
    files: ["*.py", "*.ts", "*.js"]
    message: Fast hash used for a password. Use argon2id, bcrypt or scrypt.
    severity: error
    bad_example: 'digest = hashlib.sha256(password.encode()).hexdigest()'
    good_example: 'digest = password_hasher.hash(password)'
  - id: plaintext-password-compare
    type: regex
    pattern: |-
      \b(?:user|account|row|record)(?:\.password|\[["']password["']\])\s*(?:===?|!==?)\s*(?:[\w]{1,30}\.){0,3}password\b
    files: ["*.py", "*.ts", "*.js"]
    message: Plaintext password comparison. Store a hash and use the hasher's verify function.
    severity: error
    bad_example: 'if user.password == form.password:'
    good_example: 'if password_hasher.verify(user.password_hash, form.password):'
  - id: jwt-signature-disabled
    type: regex
    pattern: |-
      \bjwt\.decode\([^\n]{0,200}(?:["']verify_signature["']\s*:\s*False|\bverify\s*=\s*False)
    files: ["*.py"]
    message: Token signature check is disabled. Verify with the key and a fixed algorithms list.
    severity: error
    bad_example: 'jwt.decode(token, options={"verify_signature": False})'
    good_example: 'jwt.decode(token, key, algorithms=["HS256"])'
  - id: jwt-no-expiry
    type: regex
    pattern: |-
      \bjwt\.sign\(\s*\{[^}\n]{0,200}\}\s*,\s*[\w.]{1,60}\s*\)
    files: ["*.ts", "*.js"]
    message: Token has no expiry. Pass expiresIn, or set an exp claim.
    severity: warning
    bad_example: 'jwt.sign({ sub: user.id }, key)'
    good_example: 'jwt.sign({ sub: user.id }, key, { expiresIn: "15m" })'
  - id: sql-string-python
    type: python_ast
    check: sql_string_building
    files: ["*.py"]
    message: SQL built from strings. Pass values as bound parameters.
    severity: error
    bad_example: 'cur.execute(f"SELECT id FROM users WHERE email = ''{email}''")'
    good_example: 'cur.execute("SELECT id FROM users WHERE email = %s", (email,))'
  - id: sql-template-js
    type: regex
    flags: i
    pattern: |-
      \.(?:query|execute|unsafe)\(\s*`\s*(?:SELECT\b|INSERT\s+INTO\b|UPDATE\s+\w+\s+SET\b|DELETE\s+FROM\b)[^`]{0,400}?(?:'%?|[=<>]\s*)\$\{
    files: ["*.ts", "*.js"]
    message: Value interpolated into SQL. Use placeholders and a values array.
    severity: error
    bad_example: 'db.query(`SELECT * FROM users WHERE email = ''${email}''`)'
    good_example: 'db.query("SELECT id FROM users WHERE email = $1", [email])'
  - id: bare-except
    type: python_ast
    check: bare_except
    files: ["*.py"]
    message: Bare except hides real failures. Catch the specific exception.
    severity: error
    bad_example: |-
      try:
          check(token)
      except:
          pass
    good_example: |-
      try:
          check(token)
      except InvalidToken:
          raise Unauthorized()
  - id: leaked-exception
    type: regex
    pattern: |-
      \bdetail\s*=\s*(?:str|repr)\(\s*(?:e|ex|exc|err|error)\s*\)|\bres(?:\.status\(\s*\d{3}\s*\))?\.(?:json|send)\(\s*(?:\{\s*(?:error|message|detail)\s*:\s*)?(?:err|error|e)\.(?:message|stack)\b
    files: ["*.py", "*.ts", "*.js"]
    message: Internal exception text sent to the client. Log it and return a fixed message.
    severity: error
    bad_example: 'raise HTTPException(status_code=500, detail=str(e))'
    good_example: 'raise HTTPException(status_code=500, detail="Internal error")'
  - id: user-enumeration
    type: regex
    flags: i
    pattern: |-
      ["'](?:no such user|(?:incorrect|wrong) password|user does not exist|email (?:not found|not registered))\b
    files: ["*.py", "*.ts", "*.js"]
    message: Sign-in error reveals which half was wrong. Return one message for both cases.
    severity: warning
    bad_example: 'detail="Incorrect password"'
    good_example: 'detail="Invalid email or password"'
  - id: auth-without-rate-limit
    type: regex_required
    flags: i
    pattern: |-
      limiter|rate.?limit|throttl
    files: ["*auth*.py", "*login*.py", "*auth*.ts", "*auth*.js"]
    message: No sign of rate limiting in this auth module. Limit attempts per account and per IP.
    severity: warning
    bad_example: '@router.post("/login")'
    good_example: '@limiter.limit("5/minute")'
---
# Backend API Hardening

Treat every byte of a request as hostile and every response as public.

## Secrets and configuration
Load keys from the environment or a secret manager into one settings object. Fail at startup when one is missing; a fallback default is a secret in source. Never log tokens, passwords or full authorization headers.

## Passwords and sign-in
- Hash with argon2id (preferred), bcrypt or scrypt through a maintained library.
- Return the same status and message for unknown account and bad password, and do comparable work in both paths so timing does not differ.
- Rate limit by account and by source address. Add backoff rather than permanent lockout.
- Password reset tokens are random, single use, short lived and stored hashed.

## Tokens and sessions
Give access tokens a short expiry and check signature, algorithm, issuer and audience on decode. For browsers prefer HttpOnly, Secure, SameSite cookies over local storage, and add CSRF protection when cookies authenticate writes.

## Authorisation
Authentication is not permission. On every object access, check that this caller owns or may act on this id. Put the check in a dependency or middleware so a new route cannot forget it, and deny by default.

## Input and output
Validate with a schema (Pydantic, Zod) that rejects unknown fields and bounds lengths, so clients cannot set `is_admin`. Use bound SQL parameters; identifiers that must be dynamic come from a fixed allow list. Use response models so password hashes never serialise. Cap body size and page size.

## Errors and transport
Log the exception with a request id; send the client a stable message and that id. Turn off debug mode. List CORS origins exactly, and never combine a wildcard with credentials. Set timeouts on every outbound call.

## Verify
Write tests for the failures: no token, expired token, another user's object, oversized body, repeated bad password.
