import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir:'./tests', timeout:60000, workers:1,
  use:{baseURL:'http://127.0.0.1:8010',channel:'chromium',headless:true,trace:'retain-on-failure'},
  reporter:'list',
  webServer:{command:'python app.py',cwd:'..',url:'http://127.0.0.1:8010/api/health',
    reuseExistingServer:!process.env.CI,timeout:60000,
    env:{INDOINVEST_DEMO:'1',INDOINVEST_NETWORK:'0',INDOINVEST_ALLOW_REFRESH:'0',PORT:'8010',INDOINVEST_DB_PATH:'data/e2e-demo.db'}}
});
