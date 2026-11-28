# ShredIt

Secure delete for Windows: overwrite the content, rename the file, remove it - and keep an audit log.

![screenshot](docs/screenshot.png)

## Problem

Deleting a file only tells the filesystem that the space can be reused. The old
data often stays on the disk until something else happens to overwrite it, and
"empty recycle bin" does not help on every system. ShredIt overwrites the file
several times with random data, adds a final zero pass, renames it to a random
name and finally removes it - so there is nothing left to recover.

## Features

- Configurable overwrite passes (`-p 3` by default, up to 35).
- Final zero pass (classic DoD-style wipe).
- Random rename before the delete, so the directory entry loses the old name.
- Folder support: files first, then the empty folders (bottom up).
- `--keep` mode: destroy the content but keep the file.
- Preview before shredding: file list, total size and estimated time.
- Audit log with size, SHA-256 before shredding and the options used.
- `hash` command to print the SHA-256 of any file.
- Desktop app (Tkinter) and CLI. No runtime dependencies.

## Install

Download `ShredIt.exe` from the
[Releases](https://github.com/hassanelsayed91/shredit/releases) page, or run
from source:

```powershell
git clone https://github.com/hassanelsayed91/shredit.git
cd shredit
python -m shredit gui
```

## Examples

```powershell
# preview
shredit plan D:\secret.docx

# shred one file with 5 passes
shredit run D:\secret.docx --passes 5 --yes

# shred a whole folder
shredit run D:\private --yes

# destroy the content but keep the file
shredit run notes.txt --keep --yes

# fingerprint a file
shredit hash notes.txt

# see what was shredded
shredit audit
```

## Safety

- Nothing happens until you confirm (or pass `--yes`).
- `--dry-run` prints the plan and touches nothing.
- The plan shows every file, its size and the estimated time before it starts.
- A clear warning: shredding cannot be undone - that is the entire point.
- An audit log records what was destroyed, for your own records.

## Honest limits

On SSDs with wear levelling, copy-on-write filesystems (OneDrive, Dropbox,
macOS APFS snapshots) and cloud storage, overwriting a file does **not**
guarantee that the old blocks are gone. ShredIt tells you exactly what it did
instead of pretending that a secure erase is absolute. For the strongest
guarantee, encrypt your drive (BitLocker) and destroy the recovery key.

## Arabic / العربية

**ShredIt** حذف آمن: كتابة بيانات عشوائية فوق محتوى الملف عدة مرات، ثم تمريرة
أصفار أخيرة، ثم تغيير الاسم لاسم عشوائي، ثم الحذف. يدعم الفولدرات (يُحذف
المحتوى أولًا ثم الفولدرات الفارغة). معاينة قبل التنفيذ مع الحجم والوقت
المتوقع، وسجل تدقيق (audit log) لما تم حذفه. **لا يوجد تراجع** — وهذا هو
مقصود الأداة. ملاحظة: على الأقراص الصلبة (SSD) وأنظمة الملفات ذات النسخ
الضمني لا يمكن ضمان محو البيانات القديمة تمامًا.

## License

MIT
