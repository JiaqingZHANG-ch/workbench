// 本机审查工具装在哪：从仓库往上找第一个放着「工具与运行环境」的文件夹；没有就用仓库里的 .tools。
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const REPO = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
export function toolHome(dir = REPO) {
  const t = path.join(dir, "工具与运行环境", "审查工具"), up = path.dirname(dir);
  return fs.existsSync(t) ? t : up === dir ? path.join(REPO, ".tools") : toolHome(up);
}
export const axePath = () => process.env.AXE_JS || path.join(toolHome(), "node_modules/axe-core/axe.min.js");
