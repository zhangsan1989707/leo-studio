import fs from 'fs';
import { Config } from '@remotion/cli/config';

Config.setVideoImageFormat('jpeg');
Config.setOverwriteOutput(true);

const browserExecutable =
  process.env.REMOTION_BROWSER_EXECUTABLE ||
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
if (fs.existsSync(browserExecutable)) {
  Config.setBrowserExecutable(browserExecutable);
}
