import subprocess, sys, time, tempfile, pathlib, os
f = pathlib.Path(tempfile.mkdtemp())
(f/"old.py").write_text("import getpass,sys\nt=getpass.getpass('Token: ')\nopen(r'%s','w').write(ascii(t))\nsys.exit('refused')\n" % (f/"got"))
(f/"old.bat").write_text('@echo off\n"%s" "%s"\necho.\npause\nexit /b\n' % (sys.executable, f/"old.py"))
for typed in ("abc\r", "abc\r\ndef\r\n", "\x16\r"):
    w = subprocess.Popen(["cmd", "/c", str(f/"old.bat")], creationflags=subprocess.CREATE_NEW_CONSOLE)
    subprocess.run([sys.executable, "type_into_window.py", str(w.pid), typed], check=True, creationflags=subprocess.DETACHED_PROCESS)
    time.sleep(3)
    print(ascii(typed), "getpass got", (f/"got").read_text(), "| window closed by itself:", w.poll() is not None)
    subprocess.run(["taskkill","/T","/F","/PID",str(w.pid)], capture_output=True)
