"""실행 파일 만들기. 윈도우에서는 build_exe.bat 을 두 번 누르면 이것이 돌아간다."""

import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

from rx_tracker import __version__

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
NAME = "RxChangeTracker"
FONTS = "rx_tracker/ui/fonts"


def main() -> int:
    windows = sys.platform == "win32"
    python = BUILD / "venv" / ("Scripts/python.exe" if windows else "bin/python")
    program = HERE / "dist" / (f"{NAME}.exe" if windows else NAME)
    print("\n실행 파일을 만듭니다. 인터넷이 필요하고 몇 분 걸립니다.\n", flush=True)
    try:
        program.unlink(missing_ok=True)  # 예전 것이 남아 새로 만든 것으로 착각하지 않게
        if not python.exists():
            venv.create(BUILD / "venv", with_pip=True, clear=True)
        run(python, "-m", "pip", "install", "--disable-pip-version-check",
            "-r", HERE / "requirements-build.txt")
        details = BUILD / "version.txt"
        details.write_text(version_details(), encoding="utf-8")
        run(python, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
            "--name", NAME, "--icon", HERE / "icon.ico", "--version-file", details, "--noupx",
            "--add-data", f"{HERE / FONTS}{os.pathsep}{FONTS}",
            "--distpath", HERE / "dist", "--workpath", BUILD / "work", "--specpath", BUILD,
            HERE / "run.py")
    except PermissionError:
        print(f"\n[멈춤] 켜져 있는 {program.name} 를 끄고 다시 해 주세요.")
        return 1
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"\n[멈춤] 만들지 못했습니다. 이 화면을 사진으로 찍어 보내 주세요.\n{error}")
        return 1
    # 보안 프로그램에 허용 목록으로 올릴 때 전산팀이 물어보는 값
    code = hashlib.sha256(program.read_bytes()).hexdigest()
    program.with_name("sha256.txt").write_text(f"{code}  {program.name}\n", encoding="utf-8")
    print(f"\n다 됐습니다. 버전 {__version__}. 이 파일 하나만 옮기면 됩니다.\n{program}")
    return 0


def version_details() -> str:
    """윈도우에서 파일의 '속성 → 자세히'에 보이는 내용."""
    numbers = tuple([*map(int, __version__.split(".")), 0])
    words = {
        "FileDescription": "처방변경 추적",
        "ProductName": "처방변경 추적",
        "OriginalFilename": f"{NAME}.exe",
        "FileVersion": __version__,
        "ProductVersion": __version__,
    }
    lines = ", ".join(f"StringStruct({key!r}, {value!r})" for key, value in words.items())
    return (
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=["
        f"StringFileInfo([StringTable('041204B0', [{lines}])]), "
        "VarFileInfo([VarStruct('Translation', [0x0412, 1200])])])\n"
    )


def run(*command: str | Path) -> None:
    subprocess.run([str(part) for part in command], check=True, cwd=HERE)


if __name__ == "__main__":
    sys.exit(main())
