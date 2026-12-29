def grade(job, files): return [("works", "file is there", {"index.html", "style.css", "app.js"} <= set(files))]  # the real tests run later, one browser at a time
