"""The build machine's user name out of the binaries' paths (source files in messages, the pdb's): python scrub_paths.py FILE...

C:\\Users\\<name>\\ -> the same length of underscores, so nothing in the file moves. Run on the package's copies only
(build-installer.ps1)."""
import getpass
import re
import sys

name = getpass.getuser()
for path in sys.argv[1:]:
    with open(path, 'rb') as f:
        data = f.read()
    count = 0
    for code in ('utf-8', 'utf-16-le'):
        a, slash = name.encode(code), '\\'.encode(code)
        find = re.compile(b'(' + re.escape('Users'.encode(code)) + b'(?:' + re.escape(slash) + b'|' + re.escape('/'.encode(code)) + b')+)' + re.escape(a), re.I)
        data, n = find.subn(lambda m: m.group(1) + ('_' * len(name)).encode(code), data)
        count += n
    with open(path, 'wb') as f:
        f.write(data)
    print(f'{path}: {count} paths')
