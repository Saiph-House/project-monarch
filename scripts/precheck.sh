#!/usr/bin/env bash
set -euo pipefail

if find . -not -path './.git/*' -name '*:Zone.Identifier' | grep -q .; then
  echo "FAIL: Zone.Identifier sidecar detected"
  exit 1
fi

for f in *_context.xml; do
  [ -f "$f" ] || continue
  python3 -c "import xml.etree.ElementTree as ET; ET.parse('$f')"
  echo "XML_OK: $f"
done

for py in workers/*.py tests/*.py; do
  [ -f "$py" ] || continue
  python3 -m py_compile "$py"
  echo "PY_OK: $py"
done

echo "PRECHECK_PASS"
