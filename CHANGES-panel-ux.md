# بهبود UX پنل مدیریت

فایل‌ها را روی ریشهٔ پروژه کپی کنید (همان مسیرها). migration ندارد.

جدید: dashboard/ui.py, dashboard/static/dashboard/css/panel-ui.css,
      dashboard/templates/dashboard/_rowcard.html, _langblocks.html
تغییر: dashboard/views.py, langtabs.py, tests.py, static/dashboard/js/panel.js,
       templates/dashboard/base.html, login.html, form.html, list.html, _field.html
کپی استاتیک (چون staticfiles/ در گیت است): staticfiles/dashboard/css/panel-ui.css, staticfiles/dashboard/js/panel.js

بعد از کپی: python manage.py collectstatic --noinput  &&  python manage.py test dashboard
