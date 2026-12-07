# -*- coding: utf-8 -*-
"""手动构建 WebView 外壳 APK（无需 Gradle）

用法：
    python android/build_apk.py

依赖：
    - JDK 17+（javac / keytool）
    - Android SDK：platforms;android-19、build-tools;34.0.0（aapt2 / d8 / zipalign / apksigner）

路径默认取本机常用位置，可用环境变量覆盖：
    KANBAN_JDK      例如 D:\\tools\\jdk-17.0.21.1+2
    ANDROID_HOME    Android SDK 根目录（也可用 ANDROID_SDK_ROOT）

产物：android/Kanban.apk（已用 android/keystore.jks 签名，可覆盖安装）
"""
import os
import subprocess
import sys
import zipfile
import shutil

# ---- 路径（相对本脚本，可移植）----
HERE = os.path.dirname(os.path.abspath(__file__))      # .../android
PROJ = HERE
DEFAULT_JDK = r"D:\15-DBai\samsung-phone\tools\jdk-17.0.21.1+2"
DEFAULT_SDK = r"D:\15-DBai\samsung-phone\android-sdk"

JDK = os.environ.get("KANBAN_JDK", DEFAULT_JDK)
SDK = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or DEFAULT_SDK

AAPT2 = os.path.join(SDK, "build-tools", "34.0.0", "aapt2.exe")
D8 = os.path.join(SDK, "build-tools", "34.0.0", "d8.bat")
ZIPALIGN = os.path.join(SDK, "build-tools", "34.0.0", "zipalign.exe")
APKSIGNER = os.path.join(SDK, "build-tools", "34.0.0", "apksigner.bat")
ANDROID_JAR = os.path.join(SDK, "platforms", "android-19", "android.jar")
JAVAC = os.path.join(JDK, "bin", "javac.exe")
KEYTOOL = os.path.join(JDK, "bin", "keytool.exe")

os.environ["JAVA_HOME"] = JDK
os.environ["PATH"] = os.path.join(JDK, "bin") + os.pathsep + os.environ.get("PATH", "")

OUT = os.path.join(PROJ, "build")
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)


def run(cmd, **kw):
    print("+", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", **kw)
    if r.stdout.strip():
        print(r.stdout.strip()[:2000])
    if r.returncode != 0:
        print("STDERR:", (r.stderr or "")[:2000])
        raise SystemExit("FAILED: %s" % " ".join(cmd))
    return r


# 1. 编译资源
reszip = os.path.join(OUT, "res.zip")
run([AAPT2, "compile", "--dir", os.path.join(PROJ, "res"), "-o", reszip])

# 2. 链接，生成 R.java 和 base.apk
gen = os.path.join(OUT, "gen")
base = os.path.join(OUT, "base.apk")
run([AAPT2, "link", "-I", ANDROID_JAR, "--manifest", os.path.join(PROJ, "AndroidManifest.xml"),
     "-R", reszip, "--java", gen, "-o", base, "--min-sdk-version", "19",
     "--target-sdk-version", "19", "--auto-add-overlay", "-A", os.path.join(PROJ, "assets")])

# 3. 编译 Java
classes = os.path.join(OUT, "classes")
os.makedirs(classes)
srcs = []
for root, _, files in os.walk(os.path.join(PROJ, "src")):
    for f in files:
        if f.endswith(".java"):
            srcs.append(os.path.join(root, f))
for root, _, files in os.walk(gen):
    for f in files:
        if f.endswith(".java"):
            srcs.append(os.path.join(root, f))
run([JAVAC, "-encoding", "utf-8", "-source", "8", "-target", "8",
     "-bootclasspath", ANDROID_JAR, "-d", classes] + srcs)

# 4. dex
dexdir = os.path.join(OUT, "dex")
os.makedirs(dexdir)
class_files = []
for root, _, files in os.walk(classes):
    for f in files:
        if f.endswith(".class"):
            class_files.append(os.path.join(root, f))
run([D8, "--lib", ANDROID_JAR, "--release", "--output", dexdir,
     "--min-api", "19"] + class_files)

# 5. 把 classes.dex 塞进 apk
merged = os.path.join(OUT, "merged.apk")
shutil.copy2(base, merged)
with zipfile.ZipFile(merged, "a", zipfile.ZIP_DEFLATED) as z:
    z.write(os.path.join(dexdir, "classes.dex"), "classes.dex")

# 6. zipalign
aligned = os.path.join(OUT, "aligned.apk")
run([ZIPALIGN, "-f", "4", merged, aligned])

# 7. 签名（固定 keystore，避免每次重建导致签名变化）
ks = os.path.join(PROJ, "keystore.jks")
if not os.path.isfile(ks):
    run([KEYTOOL, "-genkeypair", "-keystore", ks, "-alias", "kanban",
         "-storepass", "kanban123", "-keypass", "kanban123", "-keyalg", "RSA",
         "-keysize", "2048", "-validity", "10000", "-dname", "CN=Kanban,O=Local,C=CN"])

# 8. 签名
final = os.path.join(PROJ, "Kanban.apk")
run([APKSIGNER, "sign", "--ks", ks, "--ks-pass", "pass:kanban123",
     "--key-pass", "pass:kanban123", "--out", final, aligned])

print("\nOK ->", final, os.path.getsize(final), "bytes")
