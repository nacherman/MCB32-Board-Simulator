"""Build the C acceleration extension for the simulator."""
import subprocess, sys, os, platform

def build():
    src = os.path.join(os.path.dirname(__file__), "accel.c")
    ext = ".dll" if platform.system() == "Windows" else ".so"
    out = os.path.join(os.path.dirname(__file__), f"accel{ext}")
    flags = ["-O3", "-shared"]
    if platform.system() != "Windows":
        flags.append("-fPIC")
    cmd = ["gcc"] + flags + ["-o", out, src]
    print(f"Building: {' '.join(cmd)}")
    subprocess.check_call(cmd)
    print(f"Built: {out}")

if __name__ == "__main__":
    build()
