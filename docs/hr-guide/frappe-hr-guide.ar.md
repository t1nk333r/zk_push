<div dir="rtl" lang="ar">

# تطبيق Frappe HR: دليل مصوّر

إعداد: **Abdulrahman Aloqayli**

تطبيق Frappe HR هو تطبيق الويب للجوال في HRMS، على العنوان **`https://<your-site>/hrms`**. يستخدمه
الموظفون من جوالاتهم لتسجيل الحضور وطلب الإجازات والمطالبة بالمصروفات والاطلاع على قسائم الرواتب،
ويستخدمه المدراء لاعتماد طلبات فرقهم. الدخول إليه بنفس حساب نظام ERPNext.

الصور من موقع الاختبار، والأسماء والتواريخ والمبالغ فيها بيانات تجريبية. واجهة التطبيق في الصور
بالإنجليزية، لذلك تُكتب أسماء الأزرار والحقول كما تظهر على الشاشة بخط عريض.

| الجزء | لمن |
|---|---|
| [1. فتح التطبيق](#open) | الجميع |
| [2. الرئيسية](#home) | الجميع |
| [3. تسجيل الدخول والخروج](#checkin) | الجميع |
| [4. الحضور والورديات](#attendance) | الجميع |
| [5. الإجازات](#leaves) | الجميع |
| [6. المصروفات والسلف](#expenses) | الجميع |
| [7. قسائم الرواتب](#salary) | الجميع |
| [8. التنبيهات والملف الشخصي](#notifications) | الجميع |
| [9. المدراء: اعتماد طلبات الفريق](#managers) | المدراء (معتمدو الإجازات والمصروفات) |
| [10. الموارد البشرية: ما تحتاجه كل شاشة](#hr) | الموارد البشرية |

---

<a id="open"></a>

## 1. فتح التطبيق

افتح `https://<your-site>/hrms` في متصفح الجوال وادخل ببريدك الإلكتروني وكلمة المرور.

يعرض التطبيق تثبيت نفسه. اضغط **Install** لإضافة أيقونة Frappe HR إلى الشاشة الرئيسية، فيفتح بعدها
كأي تطبيق. في الآيفون استخدم في Safari **Share ← Add to Home Screen** (مشاركة ← إضافة إلى الشاشة
الرئيسية).

<p>
<img src="img/e-00-login.png" alt="تسجيل الدخول" width="280">
<img src="img/e-01-install-prompt.png" alt="تثبيت التطبيق" width="280">
</p>

التبويبات في الأسفل تفتح الأقسام الخمسة: **Home** (الرئيسية) و**Attendance** (الحضور) و**Leaves**
(الإجازات) و**Expenses** (المصروفات) و**Salary** (الراتب). الجرس في الأعلى يفتح تنبيهاتك، والدائرة
التي فيها أول حرف من اسمك تفتح ملفك الشخصي.

<a id="home"></a>

## 2. الرئيسية

في الشاشة الرئيسية زر **Check In** (تسجيل الحضور)، و**Quick Links** (روابط سريعة) لكل نماذج الطلبات،
وطلباتك.

تحت **My Requests** (طلباتي) ترى آخر طلبات الإجازة والمصروفات والحضور مع حالتها. اضغط أي طلب لفتحه.

<p>
<img src="img/e-02-home.png" alt="الرئيسية" width="280">
<img src="img/e-03-home-requests.png" alt="طلباتي" width="280">
</p>

<a id="checkin"></a>

## 3. تسجيل الدخول والخروج

1. اضغط **Check In**. تظهر نافذة بالوقت الحالي.
2. اضغط **Confirm Check In** (تأكيد).
3. تظهر في الرئيسية عبارة *Last check-in was at …* (آخر تسجيل دخول كان الساعة …) ويتحول الزر إلى
   **Check Out**. افعل الشيء نفسه عند الانصراف.

<p>
<img src="img/e-04-checkin-modal.png" alt="تأكيد تسجيل الحضور" width="280">
<img src="img/e-05-checked-in.png" alt="بعد تسجيل الحضور" width="280">
</p>

**View List** بجانب آخر تسجيل يفتح سجل تسجيلاتك.

<img src="img/e-12-checkin-list.png" alt="سجل التسجيلات" width="280">

إن طلب الموقع إذن الوصول لموقعك فاسمح له في المتصفح، فبدونه يُرفض التسجيل. البصمات على جهاز البصمة
تُحسب تسجيلات حضور أيضاً (انظر [دليل الحضور مع ZK Push](../guide/attendance-guide.ar.md)).

<a id="attendance"></a>

## 4. الحضور والورديات

تبويب **Attendance** يعرض تقويم الشهر: الأخضر حاضر، والأصفر نصف يوم، والأحمر غائب، والأزرق إجازة،
والرمادي أيام راحتك. المجاميع تحته. استخدم الأسهم لتغيير الشهر.

وفي الأسفل طلبات الحضور، ووردية العمل الحالية (**Upcoming Shifts**)، وطلبات تغيير الوردية.

<p>
<img src="img/e-06-attendance-dashboard.png" alt="تقويم الحضور" width="280">
<img src="img/e-07-attendance-dashboard-shifts.png" alt="الورديات" width="280">
</p>

### طلب حضور

ليوم عملت فيه لكنه يظهر غائباً أو تنقصه بصمة (عمل خارج المكتب أو نسيان البصمة):

1. اضغط **Request Attendance**.
2. املأ **From Date** و**To Date** (أيام كاملة، ولنصف يوم اطلب إجازة)، واختر **Reason** (*On Duty* مهمة
   عمل أو *Work From Home* عمل من المنزل) و**Justification** (المبرر، إلزامي): *Forgot to Punch In*
   (نسيت بصمة الدخول)، *Forgot to Punch Out* (نسيت بصمة الخروج)، *Device Not Working* (الجهاز لا يعمل)
   أو *Other* (أخرى). واكتب **Explanation** (الشرح)، وهو إلزامي عند اختيار *Other*.
3. اضغط **Save**. يُحفظ الطلب مسودة (**Draft**)، وتُملأ **Shift** (الوردية) إن كانت لك وردية واحدة،
   ويظهر مديرك في حقل **Approver**.
4. اضغط **Actions ← Send for Approval**. يذهب الطلب إلى مديرك (*Pending Manager*).

<p>
<img src="img/e-08-attendance-request-form.png" alt="طلب حضور جديد" width="280">
<img src="img/e-09-attendance-request-saved.png" alt="مسودة الطلب" width="280">
<img src="img/e-10-attendance-request-actions.png" alt="إرسال للاعتماد" width="280">
</p>

### طلب وردية

للعمل في وردية مختلفة لبضعة أيام: **Request a Shift**، اختر **Shift Type** (نوع الوردية) و**Approver**
(المعتمد) والتواريخ، ثم **Save**.

<img src="img/e-11-shift-request-form.png" alt="طلب وردية" width="280">

<a id="leaves"></a>

## 5. الإجازات

تبويب **Leaves** يعرض رصيد كل نوع إجازة (الأيام المتبقية من الأيام المخصصة)، وإجازاتك الأخيرة،
والعطل وأيام الراحة القادمة.

<p>
<img src="img/e-13-leaves-dashboard.png" alt="رصيد الإجازات" width="280">
<img src="img/e-14-leaves-dashboard-2.png" alt="العطل القادمة" width="280">
</p>

### طلب إجازة

1. اضغط **Request a Leave**.
2. اختر **Leave Type** (نوع الإجازة) و**From Date** و**To Date**. علّم **Half Day** لنصف يوم. يعرض
   التطبيق **Total Leave Days** (عدد الأيام) و**Leave Balance Before Application** (رصيدك قبل الطلب).
3. اكتب **Reason** (السبب). حقل **Leave Approver** معبأ باسم مديرك.
4. أرفق مستنداً إن لزم (تقرير طبي للإجازة المرضية)، ثم اضغط **Save**.

يصبح الطلب **Open** (مفتوحاً) ويصل تنبيه لمديرك، ويصلك تنبيه عند اعتماده أو رفضه.

<p>
<img src="img/e-15-leave-form.png" alt="طلب إجازة جديد" width="280">
<img src="img/e-16-leave-saved.png" alt="بعد حفظ الطلب" width="280">
</p>

**View Leave History** يعرض كل طلباتك وحالاتها.

<img src="img/e-17-leave-list.png" alt="سجل الإجازات" width="280">

<a id="expenses"></a>

## 6. المصروفات والسلف

تبويب **Expenses** يعرض ما طالبت به: المبالغ المعلقة والمعتمدة والمرفوضة، وآخر مطالباتك، ورصيد
السلف.

<p>
<img src="img/e-18-expenses-dashboard.png" alt="المطالبات" width="280">
<img src="img/e-19-expenses-dashboard-2.png" alt="رصيد السلف" width="280">
</p>

### مطالبة بمصروف

1. اضغط **Claim an Expense**.
2. اضغط **+** بجانب **Expenses**. املأ **Expense Date** (التاريخ) و**Expense Claim Type** (النوع:
   Travel سفر، Food طعام، Calls اتصالات، Medical طبي، Others أخرى) و**Description** (الوصف)
   و**Amount** (المبلغ)، ثم **Add Expense**. كرر لكل فاتورة.
3. في **Attachments** ارفع صور الفواتير.
4. اضغط **Save**. تذهب المطالبة إلى معتمد المصروفات (**Expense Approver**) بحالة *Draft*.

<p>
<img src="img/e-20-expense-item.png" alt="بند مصروف" width="280">
<img src="img/e-21-expense-claim-form.png" alt="مطالبة جديدة" width="280">
<img src="img/e-22-expense-claim-saved.png" alt="بعد حفظ المطالبة" width="280">
</p>

بعد الاعتماد تظهر المطالبة *Approved & Unpaid* (معتمدة وغير مدفوعة) حتى تصرفها المالية.

### طلب سلفة

قبل سفر أو شراء: **Request an Advance**، املأ **Purpose** (الغرض) و**Advance Amount** (المبلغ)، ثم
**Save**. تصرفها المالية، وتسوّيها لاحقاً من مطالبات المصروفات.

<img src="img/e-23-advance-form.png" alt="طلب سلفة" width="280">

<a id="salary"></a>

## 7. قسائم الرواتب

تبويب **Salary** يعرض صافي الراتب منذ بداية السنة وصفاً لكل شهر بالإجمالي والصافي. اضغط الشهر لفتح
القسيمة.

في القسيمة تبويبات: **Details** (التفاصيل)، و**Earnings & Deductions** (الاستحقاقات والاستقطاعات:
الأساسي والبدلات والتأمينات GOSI وغيرها)، و**Net Pay Info** وغيرها. زر **Download PDF** يحفظ القسيمة.

<p>
<img src="img/e-24-salary-dashboard.png" alt="قسائم الرواتب" width="280">
<img src="img/e-25-salary-slip.png" alt="تفاصيل القسيمة" width="280">
<img src="img/e-26-salary-slip-earnings.png" alt="الاستحقاقات والاستقطاعات" width="280">
</p>

<a id="notifications"></a>

## 8. التنبيهات والملف الشخصي

الجرس يعرض ما حدث لطلباتك (اعتماد أو رفض) والتذكيرات. **Mark all as read** يزيل النقطة الحمراء.

اضغط الدائرة التي فيها أول حرف من اسمك لملفك الشخصي: بيانات الموظف والشركة والتواصل والراتب، وزر
**Log Out** (تسجيل الخروج).

<p>
<img src="img/e-27-notifications.png" alt="التنبيهات" width="280">
<img src="img/e-28-profile.png" alt="الملف الشخصي" width="280">
</p>

---

<a id="managers"></a>

## 9. المدراء: اعتماد طلبات الفريق

في **Home** اضغط **Team Requests** (طلبات الفريق). تظهر طلبات الإجازة والمطالبات التي تنتظرك، وطلبات
الحضور لفريقك.

<img src="img/m-01-team-requests.png" alt="طلبات الفريق" width="280">

1. اضغط الطلب. تظهر التفاصيل: للإجازة التواريخ وعدد الأيام ورصيد الموظف والسبب.
2. اضغط **Approve** (اعتماد) أو **Reject** (رفض). يصل تنبيه للموظف.

<p>
<img src="img/m-02-leave-action-sheet.png" alt="طلب إجازة" width="280">
<img src="img/m-03-leave-approved.png" alt="تم الاعتماد" width="280">
<img src="img/m-04-expense-action-sheet.png" alt="مطالبة مصروف" width="280">
</p>

مطالبات المصروفات بالطريقة نفسها: راجع البنود والإجمالي ثم **Approve** أو **Reject**.

وطلبات الحضور (*Pending Manager*) كذلك: اضغط الطلب ثم **Approve** أو **Reject**.

---

<a id="hr"></a>

## 10. الموارد البشرية: ما تحتاجه كل شاشة

كل شاشة في التطبيق تعرض ما هو مضبوط في النظام. إن رأى موظف شاشة فارغة أو خطأ، راجع السطر الخاص بها:

| الشاشة | ما يُضبط في النظام |
|---|---|
| الدخول | **Employee ← User ID** مضبوط على حساب الشخص، وللحساب دور **Employee** |
| Check In | **HR Settings ← Allow Employee Checkin from Mobile App**. ومع تفعيل **Allow Geolocation Tracking** يجب أن يشارك الجوال موقعه |
| تقويم الحضور | سجلات الحضور: تُنشأ من التسجيلات عبر الحضور التلقائي في نوع الوردية، أو تسجلها الموارد البشرية |
| Upcoming Shifts | **Shift Assignment**، أو **Default Shift** في بيانات الموظف |
| Request a Shift | **Shift Request Approver** في بيانات الموظف |
| رصيد الإجازات | **Leave Allocation** لكل نوع إجازة (أو **Leave Policy Assignment** ينشئها) |
| Request a Leave | **Leave Approver** في بيانات الموظف (إلزامي في هذا الموقع) |
| العطل القادمة | **Holiday List** للموظف (أو للشركة) |
| Claim an Expense | **Expense Approver** في بيانات الموظف؛ وفي كل **Expense Claim Type** حساب افتراضي للشركة؛ و**Default Expense Claim Payable Account** للشركة |
| Request an Advance | **Default Employee Advance Account** للشركة، ونوعه *Receivable* (مدين) |
| قسائم الرواتب | قسائم رواتب (**Salary Slip**) مُرحّلة، و**Payroll Period** يغطي السنة (الشاشة تصفّي به، وبدونه لا تظهر أي قسيمة) |

</div>
