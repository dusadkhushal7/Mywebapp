import express from "express";
import { exec } from "child_process";
import path from "path";
import fs from "fs";

const __dirname = path.dirname(new URL(import.meta.url).pathname);
const app = express();
app.use(express.json());

// serve the static frontend + generated APKs
app.use(express.static(path.join(__dirname, "public")));
const APK_DIR = path.join(__dirname, "public", "apks");
if (!fs.existsSync(APK_DIR)) fs.mkdirSync(APK_DIR, { recursive: true });

// Adjust this path if you moved folders
const ANDROID_ROOT = path.join(__dirname, "..", "android_template");

// Choose correct gradlew for OS
const isWin = process.platform === "win32";
const GRADLEW = isWin ? "gradlew.bat" : "./gradlew";

app.post("/generate-apk", (req, res) => {
  const { url, flavor = "debug" } = req.body || {};
  if (!url || !/^https?:\/\//i.test(url)) {
    return res.status(400).json({ success: false, error: "Valid http(s) URL required" });
  }

  // Unique name per build
  const stamp = Date.now();
  const outName = `webapp_${stamp}.apk`;
  const outPath = path.join(APK_DIR, outName);

  // We pass the URL to Gradle as -PwebsiteUrl="<url>"
  // Build target: assembleDebug or assembleRelease
  const task = flavor === "release" ? "assembleRelease" : "assembleDebug";
  const cmd = `${GRADLEW} ${task} -PwebsiteUrl="${url}"`;

  // Run Gradle in the android_template folder
  const proc = exec(cmd, { cwd: ANDROID_ROOT });

  let log = "";
  proc.stdout.on("data", (d) => (log += d));
  proc.stderr.on("data", (d) => (log += d));

  proc.on("close", (code) => {
    if (code !== 0) {
      return res.status(500).json({ success: false, error: "Gradle build failed", log });
    }

    // Where the APK is placed
    const builtApk = flavor === "release"
      ? path.join(ANDROID_ROOT, "app", "build", "outputs", "apk", "release", "app-release.apk")
      : path.join(ANDROID_ROOT, "app", "build", "outputs", "apk", "debug", "app-debug.apk");

    if (!fs.existsSync(builtApk)) {
      return res.status(500).json({ success: false, error: "APK not found after build", log });
    }

    // Copy to public/apks for download
    fs.copyFileSync(builtApk, outPath);
    return res.json({ success: true, apkUrl: `/apks/${outName}` });
  });
});

const PORT = process.env.PORT || 3000;
app.listen(PORT, () => console.log(`web2apk server on http://localhost:${PORT}`));
