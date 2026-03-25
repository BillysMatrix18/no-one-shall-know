"""Build script to create standalone executable."""
import subprocess
import sys

def build():
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name", "NetworkLoadTester",
        "--add-data", "README.md:.",
        "load_tester.py"
    ]
    print("Building executable...")
    subprocess.run(cmd, check=True)
    print("Done! Executable is in the dist/ folder.")

if __name__ == "__main__":
    build()
