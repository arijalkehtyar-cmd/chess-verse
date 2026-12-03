from pathlib import Path

root = Path(SPECPATH).parent
desktop = root / "desktop"
analysis = Analysis(
    [str(desktop / "desktop_launcher.py")],
    pathex=[str(root)],
    datas=[
        (str(root / "app" / "templates"), "app/templates"),
        (str(root / "app" / "static"), "app/static"),
        (str(root / "migrations"), "migrations"),
    ],
    hiddenimports=["engineio.async_drivers.threading", "sqlite3"],
)
archive = PYZ(analysis.pure)
exe = EXE(
    archive, analysis.scripts, analysis.binaries, analysis.datas,
    name="ChessArena", console=False, icon=str(desktop / "assets" / "app_icon.ico")
)
