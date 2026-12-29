from skillgate import filefacts


def test_only_unusual_formats_are_mentioned(tmp_path):
    (tmp_path / "in").mkdir()
    for name, code in (("a.csv", "utf-8"), ("b.csv", "utf-16"), ("c.csv", "cp1252"), ("d.csv", "utf-8-sig")):
        (tmp_path / "in" / name).write_bytes("Zoë,Málaga,1\n".encode(code))
    (tmp_path / "photo.jpg").write_bytes(b"\xff\xfe\x00")
    assert filefacts.unusual(tmp_path) == ["in/b.csv: UTF-16", "in/c.csv: not UTF-8, probably Windows-1252",
                                           "in/d.csv: UTF-8 with a byte order mark"]


def test_a_character_cut_off_by_the_sample_is_fine():
    assert filefacts.text_format("aaaaë".encode()[:-1]) == ""
