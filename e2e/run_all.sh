#!/usr/bin/env bash
# Starts the three services with stand-in models (for the browser test), from the recipe-app folder:
#   PY=/path/to/python bash e2e/run_all.sh     then: python e2e/browser_test.py
# Stop them with: pkill -f run_ai_with_fakes.py; pkill -f run_backend_with_memory_users.py; pkill -f next-server
set -e
PY=${PY:-python}
$PY e2e/run_ai_with_fakes.py > /tmp/e2e_ai.log 2>&1 &
$PY e2e/run_backend_with_memory_users.py > /tmp/e2e_backend.log 2>&1 &

cd frontend
npx next build > /tmp/e2e_build.log 2>&1
rm -rf .next/standalone/.next/static && cp -r .next/static .next/standalone/.next/static
PORT=3000 node .next/standalone/server.js > /tmp/e2e_front.log 2>&1 &
cd ..

for i in $(seq 1 60); do
  if curl -sf localhost:3000 > /dev/null && curl -sf localhost:8001/health > /dev/null; then echo "services up"; exit 0; fi
  sleep 2
done
echo "services did not start, see /tmp/e2e_*.log"; exit 1
