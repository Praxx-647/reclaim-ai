import {defineConfig} from '@playwright/test'
export default defineConfig({testDir:'hosted-tests',workers:1,reporter:'line',use:{baseURL:'http://127.0.0.1:4187',channel:process.env.BROWSER_CHANNEL||'msedge',trace:'off',screenshot:'off',video:'off'},webServer:[
 {command:'npm run dev -- --host 127.0.0.1 --port 4187 --strictPort --bypass-lock',url:'http://127.0.0.1:4187'},
 {command:process.platform==='win32'?'.venv\\Scripts\\python -m uvicorn app.main:create_app --factory --port 8137':'.venv/bin/python -m uvicorn app.main:create_app --factory --port 8137',cwd:'../api',url:'http://127.0.0.1:8137/v1/health/live'}
]})
