"""Local development reload, including .env, without scanning dependencies.

Windows hidden terminals can lose Uvicorn's CTRL_C restart signal. Use a
bounded shutdown and replacement process so a detected change always reloads.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]

def snapshot():
    files=[*ROOT.joinpath('src').rglob('*.py'),ROOT/'.env',Path(__file__)]
    result={}
    for path in files:
        try:result[str(path)]=(path.stat().st_mtime_ns,path.stat().st_size)
        except FileNotFoundError:pass
    return result

def start():
    flags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=='nt' else 0
    child=subprocess.Popen([sys.executable,'-m','uvicorn','bdr_assistant.app:app','--host','127.0.0.1','--port','8080'],cwd=ROOT,creationflags=flags)
    print(f'Development backend started: PID {child.pid}. Watching src/**/*.py and .env.',flush=True)
    return child

def stop(child):
    if child.poll() is not None:return
    try:
        child.send_signal(signal.CTRL_BREAK_EVENT if os.name=='nt' else signal.SIGTERM)
        child.wait(timeout=5)
        return
    except (OSError,subprocess.TimeoutExpired):pass
    child.terminate()
    try:child.wait(timeout=5)
    except subprocess.TimeoutExpired:child.kill();child.wait()

def main():
    before=snapshot();child=start()
    try:
        while True:
            time.sleep(.75)
            if child.poll() is not None:
                raise SystemExit(child.returncode)
            after=snapshot()
            if before!=after:
                time.sleep(.3)
                print('Source/configuration change detected; restarting backend.',flush=True)
                stop(child);before=snapshot();child=start()
    finally:stop(child)

if __name__=='__main__':main()
