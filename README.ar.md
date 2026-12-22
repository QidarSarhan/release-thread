# Release Thread

<p align="center"><img src="docs/banner.svg" alt="Release Thread banner"></p>

**تغيّرت قاعدة بين إصدارين. ما الذي يحتاج إلى مراجعة؟**

يقارن [الإصدار الأول v0.1.0](https://github.com/QidarSarhan/release-thread/releases/tag/v0.1.0) بين لقطتين لإصدار المنتج ويحدّد السجلات التي تحتاج إلى مراجعة بشرية.

## تثبيت سريع

```bash
npx skills add QidarSarhan/release-thread
```

## تجربة سريعة

شغّل الأمرين من جذر المستودع. في ويندوز استبدل `python3` بـ `py -3`.

```sh
python3 -I skills/release-thread/scripts/release_thread.py demo
python3 -I skills/release-thread/scripts/release_thread.py demo --stage reviewed
```

في المثال التجريبي تغيّرت قاعدة تصدير CSV من السماح لجميع أعضاء مساحة العمل (`R-EXPORT@A`) إلى السماح للمشرفين فقط (`R-EXPORT@B`). يتحقق فريق الجودة من نجاح التصدير للمشرف ورفضه للعضو، ويراجع فريق الأمن قيود الصلاحيات. يبقى الادعاء بأن التصدير متاح لجميع الأعضاء معلّقًا. لا يتأثر اختبار تنسيق التاريخ.

يعيد الأمر الأول رمز الخروج 1 لأن أربع نتائج تحتاج إلى مراجعة. وهذا ملخص التقرير المتوقع.

```text
Summary
Changes: 1
Review required: 4
Reviewed: 0
Coverage gaps: 4
```

يعيد الأمر الثاني رمز الخروج 0 بعد تحديث الادعاء وتسجيل نتائج الاختبارات وقرارات المراجعين. تبقى فجوة واحدة في التغطية بسبب رابط المسودة القديم. راجع [نص التقريرين](docs/demo/release-thread-output.txt).

## استخدام بياناتك

حدّد مجلدًا محليًا ومسارات نسبية للقطات. استخدم بيانات تجريبية أو احذف المعلومات الحساسة قبل التشغيل. يتحقق البرنامج من بصمات المصادر ويعرض مساراتها ومواضع الاقتباس دون عرض نصوصها. يشير رمز الخروج 2 إلى خطأ في المدخلات أو طريقة الاستخدام أو تجاوز الحدود.

راجع [الأوامر](skills/release-thread/SKILL.md) و[تنسيق البيانات](skills/release-thread/references/input-format.md) و[الحدود](skills/release-thread/references/limits.md) و[سياسة الأمان](SECURITY.md).

## التثبيت والتحقق

لإنشاء الحزمة `dist/release-thread-skill.zip` شغّل `python3 -I tools/build.py --dist`. يمكنك أيضًا نسخ مجلد `skills/release-thread/` كاملًا إلى [الموقع المناسب لبيئتك](README.md#install). اطلب تشغيل المثال صراحة قبل استخدام بياناتك.

تشغّل [اختبارات التكامل المستمر](https://github.com/QidarSarhan/release-thread/actions/workflows/ci.yml) الأمرين التاليين على أوبونتو وويندوز باستخدام Python 3.11 وعلى macOS باستخدام Python 3.14.

```sh
python -I -W error -m unittest discover -s tests
python -I tools/build.py --check
```

الترخيص [Apache-2.0](LICENSE).
