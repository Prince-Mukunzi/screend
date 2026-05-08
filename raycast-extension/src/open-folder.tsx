import { closeMainWindow, showHUD, open } from "@raycast/api";
import { homedir } from "os";
import { join } from "path";

export default async function OpenFolder() {
  const folder = join(homedir(), "Documents", "screenshots");
  await open(folder);
  await showHUD("Opened Screenshots folder");
  await closeMainWindow();
}
