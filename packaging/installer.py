"""Windows x64, per-user MSI. Build with CPython 3.12."""

import msilib as msi
import sys
import uuid
from msilib import add_data, schema, sequence
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path.cwd()))
from forexam import __version__

UPGRADE = "{9FC0E988-84DF-46B2-A0D7-A6A5D8E6D117}"
ROOT = Path("dist/ForExam").resolve()


def guid(key):
    return "{" + str(uuid.uuid5(uuid.UUID(UPGRADE), key)).upper() + "}"


def build(out):
    exe = ROOT / "ForExam.exe"
    if not exe.is_file():
        raise FileNotFoundError(exe)
    db = msi.init_database(
        str(out), schema, "ForExam", guid(__version__), __version__, "ForExam"
    )
    info = db.GetSummaryInformation(2)
    info.SetProperty(msi.PID_WORDCOUNT, 10)
    info.SetProperty(msi.PID_TEMPLATE, "x64;1033")
    info.Persist()
    for table in sequence.tables:
        rows = []
        for name, cond, pos in getattr(sequence, table):
            if pos < 0:
                continue
            if name == "RemoveExistingProducts":
                pos = 1510
            if name == "LaunchConditions":
                pos = 250
            rows.append((name, cond, pos))
        add_data(db, table, rows)
    add_data(
        db,
        "Property",
        [
            ("UpgradeCode", UPGRADE),
            ("SecureCustomProperties", "PREVIOUS;NEWER"),
            ("ARPNOMODIFY", "1"),
            ("ARPPRODUCTICON", "ForExam.ico"),
        ],
    )
    add_data(
        db,
        "Upgrade",
        [
            (UPGRADE, "0.0.0", __version__, None, 256, None, "PREVIOUS"),
            (UPGRADE, __version__, None, None, 2, None, "NEWER"),
        ],
    )
    add_data(
        db,
        "LaunchCondition",
        [("Installed OR NOT NEWER", "A newer version of ForExam is installed.")],
    )
    add_data(
        db,
        "Icon",
        [("ForExam.ico", msi.Binary(str(Path("build/ForExam.ico").resolve())))],
    )
    add_data(
        db,
        "Directory",
        [
            ("TARGETDIR", None, "SourceDir"),
            ("LocalAppDataFolder", "TARGETDIR", "."),
            ("Apps", "LocalAppDataFolder", "Programs"),
            ("INSTALLDIR", "Apps", "ForExam"),
            ("DesktopFolder", "TARGETDIR", "."),
            ("ProgramMenuFolder", "TARGETDIR", "."),
        ],
    )
    add_data(db, "Feature", [("Main", None, "ForExam", None, 1, 1, "INSTALLDIR", 0)])
    dirs = {ROOT: "INSTALLDIR"}
    cab = msi.CAB("app.cab")
    files = []
    components = []
    keys = []
    for n, path in enumerate(sorted(ROOT.rglob("*")), 1):
        rel = path.relative_to(ROOT)
        if rel.parts[0] not in ("ForExam.exe", "_internal") or path.name in (
            ".env",
            "settings.json",
            "forexam.sqlite3",
        ):
            raise ValueError(rel)
        name = f"X{n:07X}|{path.name}"
        if path.is_dir():
            dirs[path] = f"D{n}"
            add_data(db, "Directory", [(dirs[path], dirs[path.parent], name)])
            continue
        ident = uuid.uuid5(uuid.UUID(UPGRADE), rel.as_posix()).hex
        comp = "C" + ident
        key = "R" + ident
        components.append(
            (comp, guid(rel.as_posix()), dirs[path.parent], 260, None, key)
        )
        keys.append((key, 1, r"Software\ForExam\Components", ident, "1", comp))
        seq, fid = cab.append(str(path), path.name, f"F{n}")
        files.append((fid, comp, name, path.stat().st_size, None, None, 512, seq))
        if path == exe:
            add_data(
                db,
                "Shortcut",
                [
                    (
                        dest + "Link",
                        dest,
                        "ForExam",
                        comp,
                        "[#" + fid + "]",
                        None,
                        "ForExam",
                        None,
                        "ForExam.ico",
                        0,
                        1,
                        "INSTALLDIR",
                    )
                    for dest in ("DesktopFolder", "ProgramMenuFolder")
                ],
            )
    add_data(db, "Component", components)
    add_data(db, "Registry", keys)
    add_data(db, "FeatureComponents", [("Main", c[0]) for c in components])
    add_data(db, "File", files)
    print(f"Compressing {len(files)} files", flush=True)
    cab.commit(db)
    db.Commit()


if __name__ == "__main__":
    with TemporaryDirectory(dir="build") as folder:
        dest = Path(folder).resolve() / f"ForExam-{__version__}-x64.msi"
        build(dest)
        print(dest.replace(ROOT.parent / dest.name))
