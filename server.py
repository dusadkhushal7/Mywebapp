import os
import shutil
import tempfile
import json
import re
import subprocess
from flask import Flask, request, jsonify, send_file, abort

# ===== CONFIG - update these paths =====
TEMPLATE_PROJECT_PATH = r"C:\Users\Khushal\AndroidStudioProjects\WebviewTemplate"  # <-- change this
MAIN_ACTIVITY_REL_PATH = os.path.join("app", "src", "main", "java", "com", "example", "webviewapp", "MainActivity.kt")
GRADLEW = "gradlew"  # on windows it's "gradlew.bat" if calling directly, subprocess will handle
# =======================================

app = Flask(__name__)

def replace_in_file(path, old, new):
    with open(path, "r", encoding="utf-8") as f:
        s = f.read()
    s2 = s.replace(old, new)
    with open(path, "w", encoding="utf-8") as f:
        f.write(s2)

@app.route('/')
def home():
    return send_file('index.html')

@app.route('/build', methods=['POST'])
def build():
    data = request.get_json()
    if not data or 'url' not in data:
        return "JSON with 'url' is required", 400
    url = data['url'].strip()
    package_suffix = data.get('packageSuffix', '').strip()

    if not (url.startswith("http://") or url.startswith("https://")):
        return "URL must start with http:// or https://", 400

    # create temp copy of template
    tmpdir = tempfile.mkdtemp(prefix="web2apk_")
    try:
        project_copy = os.path.join(tmpdir, "project")
        shutil.copytree(TEMPLATE_PROJECT_PATH, project_copy)

        # replace placeholder in MainActivity.kt
        main_activity_path = os.path.join(project_copy, MAIN_ACTIVITY_REL_PATH)
        if not os.path.exists(main_activity_path):
            return f"MainActivity not found at {main_activity_path}", 500

        # replace the placeholder token with the real URL (escape quotes)
        replace_in_file(main_activity_path, '<<< REPLACE_ME_URL >>>', url)

        # optionally change applicationId in app/build.gradle so multiple apps can be installed
        if package_suffix:
            build_gradle = os.path.join(project_copy, "app", "build.gradle")
            if os.path.exists(build_gradle):
                with open(build_gradle, "r", encoding="utf-8") as f:
                    bg = f.read()
                # find applicationId "com.example.webviewapp"
                bg2 = re.sub(r'applicationId\s+"(.*?)"', lambda m: f'applicationId "{m.group(1)}.{package_suffix}"', bg, count=1)
                with open(build_gradle, "w", encoding="utf-8") as f:
                    f.write(bg2)

        # run gradle assembleDebug
        # make gradlew executable on unix
        gradlew_path = os.path.join(project_copy, "gradlew")
        if os.name != 'nt':  # unix
            try:
                os.chmod(gradlew_path, 0o755)
            except Exception:
                pass

        # Run gradle build
        proc = subprocess.run([gradlew_path, "assembleDebug"], cwd=project_copy, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, shell=(os.name=='nt'), timeout=600)
        output = proc.stdout.decode('utf-8', errors='ignore')

        # find apk
        apk_path = os.path.join(project_copy, "app", "build", "outputs", "apk", "debug", "app-debug.apk")
        if not os.path.exists(apk_path):
            # return gradle log for debugging
            return jsonify({"message":"Build failed", "log": output}), 500

        # copy apk to a public place to serve
        out_apk = os.path.join(tmpdir, "app-debug.apk")
        shutil.copyfile(apk_path, out_apk)

        download_url = f"/download/{os.path.basename(tmpdir)}"
        # move the apk into a folder named by tmpdir basename
        serve_dir = os.path.join(os.getcwd(), "built_apks")
        os.makedirs(serve_dir, exist_ok=True)
        final_apk_path = os.path.join(serve_dir, os.path.basename(tmpdir) + ".apk")
        shutil.copyfile(out_apk, final_apk_path)

        return jsonify({"message":"Build succeeded", "download": f"/download/{os.path.basename(tmpdir)}.apk"})
    except subprocess.TimeoutExpired:
        return "Build timed out", 500
    except Exception as e:
        return f"Error: {str(e)}", 500
    finally:
        # DO NOT remove tmpdir if you want to keep artifacts. We will keep built_apks instead.
        pass

@app.route('/download/<filename>')
def download(filename):
    serve_dir = os.path.join(os.getcwd(), "built_apks")
    path = os.path.join(serve_dir, filename)
    if not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True)

if __name__ == "__main__":
    app.run(debug=True, port=8000)
