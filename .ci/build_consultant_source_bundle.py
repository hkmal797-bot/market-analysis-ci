import hashlib, json, os, re, shutil, subprocess, zipfile
from pathlib import Path
from datetime import datetime, timezone

ws = Path(os.environ["GITHUB_WORKSPACE"])
out = Path(os.environ["OUTPUT_ROOT"])
priv, ci = ws / "private-source", ws / "ci-source"
dest = out / "MarketAnalysis-AI-Consultant-Source"
out.mkdir(parents=True, exist_ok=True)
if dest.exists(): shutil.rmtree(dest)
pdir, cdir = dest / "01_PRIVATE_APPLICATION_SOURCE", dest / "02_PUBLIC_CI_AND_VALIDATION"
pdir.mkdir(parents=True); cdir.mkdir(parents=True)
PRIVATE_SHA, CI_SHA = os.environ["PRIVATE_SHA"], os.environ["CI_SHA"]

skip_dirs = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv", "venv", "node_modules", ".marketanalysis-runtime"}
skip_ext = {".pem", ".key", ".p12", ".pfx", ".p7b", ".p7c", ".der", ".crt", ".sqlite", ".sqlite3", ".db", ".log"}
skip_names = {".env", ".env.local", ".env.production", "credentials.json", "secrets.json", "service-account.json"}
patterns = [
 ("private-key-block", re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
 ("GitHub-token", re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
 ("AWS-access-key", re.compile(rb"\bAKIA[0-9A-Z]{16}\b")),
 ("Slack-token", re.compile(rb"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
 ("Stripe-live-secret", re.compile(rb"\bsk_live_[A-Za-z0-9]{16,}\b")),
]
stats, omitted = {}, []

def digest(path):
 h=hashlib.sha256()
 with path.open("rb") as f:
  for block in iter(lambda:f.read(1024*1024), b""): h.update(block)
 return h.hexdigest()

def copy_repo(repo, target, label):
 raw=subprocess.check_output(["git","ls-files","-z"],cwd=repo)
 paths=[x.decode("utf-8","surrogateescape") for x in raw.split(b"\0") if x]
 kept=[]; total=0
 for rel in paths:
  src=repo/rel; p=Path(rel); name=p.name.lower()
  if (any(part.lower() in skip_dirs for part in p.parts) or name in skip_names
      or name.startswith(".env.") or p.suffix.lower() in skip_ext
      or name.endswith((".secret",".secrets",".credential",".credentials"))):
   omitted.append({"repo":label,"path":rel,"reason":"local, credential-like or runtime file"}); continue
  if src.is_symlink() or not src.is_file():
   omitted.append({"repo":label,"path":rel,"reason":"non-regular file"}); continue
  data=src.read_bytes()
  for code, pattern in patterns:
   if pattern.search(data): raise RuntimeError(f"Credential scan failed ({code}) in {label}:{rel}; publishing aborted.")
  dst=target/rel; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
  kept.append(rel); total += len(data)
 stats[label]={"tracked":len(paths),"packaged":len(kept),"bytes":total,"paths":kept}

copy_repo(priv,pdir,"hkmal797-bot/market-analysis-system")
copy_repo(ci,cdir,"hkmal797-bot/market-analysis-ci")
private_tree=subprocess.check_output(["git","rev-parse",f"{PRIVATE_SHA}^{{tree}}"],cwd=priv,text=True).strip()
ci_tree=subprocess.check_output(["git","rev-parse",f"{CI_SHA}^{{tree}}"],cwd=ci,text=True).strip()

ar=f"""# حزمة الفحص المستقل — MARKET ANALYSIS AI

هذه حزمة مصدر فعلية وليست تقريراً وصفياً. تحتوي الملفات المتعقبة في المستودعين عند نقطتي Git ثابتتين.

التطبيق الخاص:
- المستودع: hkmal797-bot/market-analysis-system
- Commit: {PRIVATE_SHA}
- Git tree: {private_tree}

الاختبارات وCI:
- المستودع: hkmal797-bot/market-analysis-ci
- Commit: {CI_SHA}
- Git tree: {ci_tree}

## محتويات الحزمة
- 01_PRIVATE_APPLICATION_SOURCE: التطبيق ومكوناته، المحركات، الأدوات، واجهة المستخدم، الاختبارات، التوثيق، التشغيل والتغليف.
- 02_PUBLIC_CI_AND_VALIDATION: مستودع الاختبارات وسير GitHub Actions وأدوات التحقق.
- MANIFEST.json: جرد الملفات والأعداد والأحجام وبصمات SHA-256.
- SHA256SUMS.txt: بصمات الملفات للتحقق من سلامة الحزمة.
- SECURITY_AND_EXCLUSIONS.md: الاستبعادات وحدود فحص الأسرار.

هذه لقطة كاملة للملفات المتعقبة عند هذين الـ commits، وليست نسخة من سجل Git التاريخي. استُبعدت مجلدات .git عمداً لتجنب نقل أسرار قديمة حُذفت لاحقاً. يمكن للمستشار طلب صلاحية قراءة للمستودعين عند الحاجة إلى سجل commits أو blame.

## بيئة الفحص وتشغيل الاختبارات
استخدم Python 3.13 أو أحدث. ابدأ بمراجعة ساكنة، ولا تضع مفاتيح EODHD أو Alpaca ولا تبدأ التطبيق أو ترسل أوامر أثناء المراجعة الأولية.

Linux/macOS:
  cd 01_PRIVATE_APPLICATION_SOURCE
  python3.13 -m pip install cryptography==50.0.2 tzdata==2026.6
  python3.13 -m compileall -q src tools scripts
  PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3.13 -m unittest discover -s tests -v

Windows PowerShell:
  cd 01_PRIVATE_APPLICATION_SOURCE
  py -3.13 -m pip install cryptography==50.0.2 tzdata==2026.6
  $env:PYTHONPATH = "src"
  $env:PYTHONDONTWRITEBYTECODE = "1"
  py -3.13 -m compileall -q src tools scripts
  py -3.13 -m unittest discover -s tests -v

إذا فشل اختبار بسبب اعتماد أو بيئة خارجية، سجله كفشل بيئي منفصل عن فشل منطق البرنامج. لا تشغّل اختباراً يتطلب حساباً أو اتصالاً خارجياً قبل عزل أثره.

## محاور المراجعة ذات الأولوية
1. دورة القرار V631/V644: هل تُفحص المراكز المفتوحة في كل دورة حتى دون نجاح اختيار استراتيجية دخول؟
2. هل يحتفظ النظام باستراتيجية الدخول عند تقييم الخروج؟ وما حدود هذا الربط؟
3. دفتر المحفظة V630 وموصل Alpaca V626: إغلاق كامل المركز مع بقاء سقوف الشراء.
4. وقف الخسارة 5%: حفظ المستوى، تطبيقه على المراكز القديمة، فجوات الأسعار والتنفيذ الجزئي.
5. الأوامر المعلقة، المصالحة، التعبئات الجزئية، إعادة التشغيل، وتكرار الإشارات.
6. صلاحية بيانات EODHD واكتمالها وهوية الإدراج وحقوق الاستخدام.
7. ضمان Alpaca Paper فقط وعدم إمكان الوصول إلى مسارات Live.
8. الاسترداد بعد الأعطال، سجل التدقيق، وحدود التشغيل الآمن.

## حقائق وحدود مهمة
- EODHD هو مزود بيانات السوق المعتمد؛ Twelve Data متقاعد من التشغيل.
- Alpaca مخصص لـ Paper؛ يجب أن يبقى التداول الحقيقي معطلاً.
- نجاح الاختبارات لا يثبت اشتراك EODHD أو صلاحية Intraday أو ترخيص البيانات أو اتصال Alpaca.
- لا توجد أدلة كافية لإثبات ربحية استراتيجية.
- وقف الخسارة 5% ليس ضماناً لسعر تنفيذ محدد، خصوصاً في فجوات السوق أو نقص السيولة.
- لا تعتبر الحزمة أو نجاح الاختبارات إذناً بتشغيل Paper أو Live.

## أدلة الإصلاحات الأخيرة
- إصلاحات PR الخاص #1047: https://github.com/hkmal797-bot/market-analysis-system/pull/1047
- اختبار التكامل PR الخاص #1048: https://github.com/hkmal797-bot/market-analysis-system/pull/1048
- CI العام #52918969523: https://github.com/hkmal797-bot/market-analysis-ci/actions/runs/52918969523
- SHA الذي اختُبر حينها: c8dcab1de1669732d78e6065a49db2bdc3d8dd80
- النتائج المسجلة على Ubuntu وWindows: V631 22 passed، V644 17 passed، Ledger 24 passed، Alpaca 17 passed (80 لكل نظام). هذه نتائج تاريخية وليست إعادة تشغيل خلال إنشاء الحزمة.
- إصلاحات الإنتاج دُمجت في main بالـ commit 5c46ab9310202b945240730360e86998b56c1360.
- اختبار التكامل دُمج بالـ commit {PRIVATE_SHA}؛ هذا الدمج أضاف الاختبار فقط ولم يغير كود الإنتاج.

## المخرجات المطلوبة من المستشار
تقرير مستقل يحدد عيوباً مؤكدة بمسارات الكود، وتصنيف المخاطر، والاختبارات التي أعاد تشغيلها ونتائجها، وما يمنع أول دورة Paper، وأي مانع تشغيل لا ينبغي تجاوزه.
"""
en=f"""# Independent Technical Review — MARKET ANALYSIS AI

This is a real source handoff package, not a narrative-only briefing. It contains the tracked files from both repositories at immutable commits:
- Private application: {PRIVATE_SHA}
- Public CI/validation: {CI_SHA}

Begin with static review. Use Python 3.13+. Do not configure EODHD or Alpaca credentials, start the dashboard, or submit orders during initial review.

Linux/macOS:
  cd 01_PRIVATE_APPLICATION_SOURCE
  python3.13 -m pip install cryptography==50.0.2 tzdata==2026.6
  python3.13 -m compileall -q src tools scripts
  PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3.13 -m unittest discover -s tests -v

Windows PowerShell:
  cd 01_PRIVATE_APPLICATION_SOURCE
  py -3.13 -m pip install cryptography==50.0.2 tzdata==2026.6
  $env:PYTHONPATH = "src"
  $env:PYTHONDONTWRITEBYTECODE = "1"
  py -3.13 -m compileall -q src tools scripts
  py -3.13 -m unittest discover -s tests -v

Review V631/V644 open-position processing; strategy ownership during exits; V630/Alpaca full-position exits with buy caps unchanged; the 5% stop; pending orders and partial fills; EODHD data rights, freshness and listing identity; Paper-only broker boundaries; and restart/recovery/audit behavior.

EODHD is the sole runtime market-data provider; Twelve Data is retired. Alpaca is Paper-only. Passing tests do not prove provider entitlement, data rights, broker connectivity, strategy profitability or operational readiness.

Recent evidence:
- Private PR #1047: https://github.com/hkmal797-bot/market-analysis-system/pull/1047
- Private PR #1048: https://github.com/hkmal797-bot/market-analysis-system/pull/1048
- Public CI run #52918969523: https://github.com/hkmal797-bot/market-analysis-ci/actions/runs/52918969523
- Historical tested SHA: c8dcab1de1669732d78e6065a49db2bdc3d8dd80
- Historical Ubuntu and Windows results: V631 22, V644 17, Ledger 24, Alpaca 17 passed (80 per OS). Not rerun during bundle creation.
"""
(dest/"START_HERE_AR.md").write_text(ar,encoding="utf-8")
(dest/"START_HERE_EN.md").write_text(en,encoding="utf-8")
(dest/"SECURITY_AND_EXCLUSIONS.md").write_text(
"""# Security and excluded files

This is a source-only handoff, not an operational credential pack.
- Local environment files, private-key/certificate containers, local databases and runtime logs are excluded by filename/extension.
- The build rejects common high-confidence credential formats: PEM private-key blocks, GitHub PATs, AWS access-key IDs, Slack tokens and Stripe live secret keys.
- Git history is excluded to avoid shipping credentials that may have been committed and later removed.
- No EODHD/Alpaca requests or order submissions occur during packaging.
- This screening is a precaution, not a guarantee against every possible secret format or personal-data pattern. Review before forwarding further.
""",encoding="utf-8")

inventory=[]
for f in sorted(x for x in dest.rglob("*") if x.is_file()):
 inventory.append({"path":f.relative_to(dest).as_posix(),"bytes":f.stat().st_size,"sha256":digest(f)})
manifest={
 "schema":"MARKET_ANALYSIS_AI_CONSULTANT_SOURCE_BUNDLE_V1",
 "created_utc":datetime.now(timezone.utc).isoformat(),
 "repositories":{
  "hkmal797-bot/market-analysis-system":{"commit":PRIVATE_SHA,"tree":private_tree,"tracked":stats["hkmal797-bot/market-analysis-system"]["tracked"],"packaged":stats["hkmal797-bot/market-analysis-system"]["packaged"],"bytes":stats["hkmal797-bot/market-analysis-system"]["bytes"]},
  "hkmal797-bot/market-analysis-ci":{"commit":CI_SHA,"tree":ci_tree,"tracked":stats["hkmal797-bot/market-analysis-ci"]["tracked"],"packaged":stats["hkmal797-bot/market-analysis-ci"]["packaged"],"bytes":stats["hkmal797-bot/market-analysis-ci"]["bytes"]}
 },
 "excluded_files":omitted,"security_scan":"passed common high-confidence credential-format scan",
 "git_history":"excluded; exact commit and tree identifiers are pinned","files":inventory
}
(dest/"MANIFEST.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
sums=[]
for f in sorted(x for x in dest.rglob("*") if x.is_file() and x.name!="SHA256SUMS.txt"):
 sums.append(f"{digest(f)}  {f.relative_to(dest).as_posix()}")
(dest/"SHA256SUMS.txt").write_text("\n".join(sums)+"\n",encoding="utf-8")

zip_path=out/"MarketAnalysis-AI-Consultant-Source-e62dcd14.zip"
with zipfile.ZipFile(zip_path,"w",zipfile.ZIP_DEFLATED,compresslevel=7) as z:
 for f in sorted(x for x in dest.rglob("*") if x.is_file()):
  z.write(f,arcname=f"MarketAnalysis-AI-Consultant-Source/{f.relative_to(dest).as_posix()}")
with zipfile.ZipFile(zip_path) as z:
 if z.testzip() is not None: raise RuntimeError("ZIP integrity test failed")
summary=[
 "# Consultant source bundle",f"- File: {zip_path.name}",f"- Size: {zip_path.stat().st_size:,} bytes",
 f"- SHA-256: {digest(zip_path)}",f"- Private source SHA: {PRIVATE_SHA}",f"- Public CI SHA: {CI_SHA}",
 f"- Private source files: {stats['hkmal797-bot/market-analysis-system']['packaged']}/{stats['hkmal797-bot/market-analysis-system']['tracked']}",
 f"- Public CI files: {stats['hkmal797-bot/market-analysis-ci']['packaged']}/{stats['hkmal797-bot/market-analysis-ci']['tracked']}",
 f"- Excluded tracked files: {len(omitted)}","- ZIP integrity: PASS","- Credential-format scan: PASS"]
(out/"package-summary.txt").write_text("\n".join(summary)+"\n",encoding="utf-8")
print("\n".join(summary))
