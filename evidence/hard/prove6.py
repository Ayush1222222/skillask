import sys; from concurrent.futures import ProcessPoolExecutor; import tasks2 as t
if __name__ == "__main__":
    j = [(f, s) for f in sys.argv[1].split(",") for s in map(int, sys.argv[2].split(","))]
    with ProcessPoolExecutor(5) as p: r = list(p.map(t.prove, *zip(*j)))
    print(*[x[1] for x in r], sep="\n"); sys.exit(not all(x[0] for x in r))
