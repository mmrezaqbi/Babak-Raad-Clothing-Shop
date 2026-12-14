<div align="center">

<img src="assets/banner.svg" alt="Babak Raad Clothing Shop" width="100%">

<br><br>

<p>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/Django-6.1-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django 6.1">
  <img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Bootstrap-5.3-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white" alt="Bootstrap 5.3">
  <img src="https://img.shields.io/badge/License-MIT-E9C48A?style=for-the-badge" alt="MIT license">
</p>

<p>A multilingual clothing store with a custom admin panel, Iranian payment gateways, SEO tooling and built-in analytics.</p>

<p>
  <a href="#-features"><b>Features</b></a> &nbsp;•&nbsp;
  <a href="#-architecture"><b>Architecture</b></a> &nbsp;•&nbsp;
  <a href="#-quick-start"><b>Quick Start</b></a> &nbsp;•&nbsp;
  <a href="#%EF%B8%8F-configuration"><b>Configuration</b></a> &nbsp;•&nbsp;
  <a href="#-payments"><b>Payments</b></a> &nbsp;•&nbsp;
  <a href="#-deployment"><b>Deployment</b></a>
</p>

</div>

---

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">
<h3>🛍️ Storefront</h3>
<ul>
<li>Nested categories, colors, sizes and per-variant stock</li>
<li>Size charts, specifications and per-language galleries</li>
<li>Filtering, sorting, pagination and live search</li>
<li>Timed discounts, last-size offers and moderated reviews</li>
</ul>
</td>
<td width="50%" valign="top">
<h3>🛒 Shopping & Accounts</h3>
<ul>
<li>Guest and member carts, merged on login</li>
<li>Wishlist and comparison of up to 4 products</li>
<li>Transactional checkout with stock reservation</li>
<li>Email login, address book, order history and reorder</li>
</ul>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<h3>🌍 Localization</h3>
<ul>
<li>Persian (default), English and Arabic</li>
<li>Toman, USD and five Arab currencies</li>
<li>Jalali, Gregorian and Hijri calendars</li>
<li>Manually set prices per currency</li>
</ul>
</td>
<td width="50%" valign="top">
<h3>📈 SEO & Insights</h3>
<ul>
<li>Sitemap, robots.txt, JSON-LD and Open Graph</li>
<li>Multilingual articles and custom pages</li>
<li>Built-in analytics that stores no IP addresses</li>
<li>Order attribution via UTM, ad click IDs and referrer</li>
</ul>
</td>
</tr>
</table>

## 🧱 Architecture

```mermaid
flowchart LR
    V([Visitor]) --> S[Shop / Blog / Deals]
    S --> C[Cart] --> O[Orders] --> P[Payments] --> G([Bank gateway])
    A([Admin]) --> D[Dashboard /panel/]
    D --> DB[(PostgreSQL)]
    S --> DB
    O --> DB
```

<details>
<summary><b>📂 Project structure</b></summary>

```text
.
├── config/        # settings, URLs, sitemaps, Django admin site
├── shop/          # products, categories, variants, currencies, reviews
├── cart/          # shopping cart
├── orders/        # checkout, orders, attribution, reports
├── payments/      # gateway adapters and payment flow
├── accounts/      # authentication, profile, addresses
├── wishlist/      # wishlist and compare
├── deals/         # discounts and last-size offers
├── blog/          # home page, articles, pages, search, SEO tags
├── dashboard/     # custom admin panel
├── analytics/     # page view statistics
├── localdates/    # Jalali / Gregorian / Hijri dates
├── templates/     # site templates
├── static/        # CSS, JS, images, vendor libraries
├── locale/        # Persian and Arabic translations
└── manage.py
```

</details>

## 🚀 Quick Start

**Requirements:** Python 3.12+, PostgreSQL and GNU gettext.

On Ubuntu / Debian:

```bash
sudo apt install postgresql libpq-dev python3-dev python3-venv build-essential gettext
```

**1. Clone and install**

```bash
git clone https://github.com/mmrezaqbi/Babak-Raad-Clothing-Shop.git
cd Babak-Raad-Clothing-Shop
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**2. Create the database**

```bash
sudo -u postgres psql -c "CREATE DATABASE babakraad;"
sudo -u postgres psql -c "ALTER USER postgres PASSWORD 'your-password';"
```

**3. Configure the environment**

```bash
cp env.example .env            # Windows: copy env.example .env
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

Put the generated key in `SECRET_KEY` and your database password in `DB_PASSWORD`.

**4. Run**

```bash
python manage.py migrate
python manage.py compilemessages -l fa -l ar
python manage.py createsuperuser
python manage.py seed_panel    # optional: starter header and footer
python manage.py runserver
```

| Page | URL |
|---|---|
| Storefront (`fa`, `en`, `ar`) | `http://127.0.0.1:8000/en/` |
| Store panel | `http://127.0.0.1:8000/panel/` |
| Django admin | `http://127.0.0.1:8000/admin/` |

## ⚙️ Configuration

| Variable | Description | Default |
|---|---|---|
| `SECRET_KEY` | Django secret key | **required** |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL credentials | **required** |
| `DB_HOST`, `DB_PORT` | Database address | `localhost`, `5432` |
| `DEBUG` | Development mode | `False` |
| `ALLOWED_HOSTS` | Comma-separated host names | empty |
| `SITE_URL` | Canonical site URL for SEO | `http://127.0.0.1:8000` |
| `CSRF_TRUSTED_ORIGINS` | Trusted origins | empty |
| `BEHIND_PROXY` | Running behind a reverse proxy | `False` |
| `SECURE_SSL_REDIRECT` | Redirect to HTTPS | on when `DEBUG` is off |
| `SECURE_HSTS_SECONDS` | HSTS duration | `31536000` (`0` in debug) |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD` | Extra HSTS options | `False` |

## 📊 SEO report (Google Search Console)

The panel's **گزارش سئو** page shows clicks, impressions, CTR, average position, ranking drops, sitemap pages
without impressions, index problems and the state of the sitemaps.

1. In [Google Cloud Console](https://console.cloud.google.com/) make a project, enable **Google Search Console API**,
   create a **service account** and download a JSON key.
2. In Search Console → Settings → Users and permissions, add the service account's e-mail address (Full).
3. Copy the key to the server, outside the project folder, readable only by the site's user (`chmod 600`), and set
   `GSC_SITE_URL` and `GSC_CREDENTIALS_FILE` in `.env` (see `env.example`).
4. Test, then download:

   ```bash
   python manage.py migrate
   python manage.py sync_search_console --check
   python manage.py sync_search_console
   ```

5. Run it every day with cron, for example:
   `15 6 * * * cd /path/to/project && venv/bin/python manage.py sync_search_console`

Each run checks up to 200 sitemap addresses in URL Inspection (`--inspect N` changes it; Google allows 2000 a day).
If the server cannot reach Google directly, the command honours the `HTTPS_PROXY` environment variable.
Staff who are not superusers need the permission *view daily total* of the `searchconsole` app.

## 💳 Payments

<div align="center">

`Zarinpal` `Zibal` `Saman` `Mellat` `Vandar` `PayPing` `NextPay` `Aqaye Pardakht`

</div>

- Configure gateways in the **Payments** section of `/panel/` (superuser only).
- Settlement can be online, cash on delivery, or both.
- Online payment is available for **Toman** orders once a gateway is active.
- Every payment is verified server-to-server.
- Sandbox mode is available for Zarinpal, Zibal and Aqaye Pardakht.

Gateway credentials are **encrypted at rest** (Fernet). Put a dedicated key in `PAYMENT_ENCRYPTION_KEYS`
(environment or secret manager, never the database or git) and keep a copy of it outside the server:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**Key rotation** (once a year, and after any suspected leak or staff change): put the new key *first*
(`PAYMENT_ENCRYPTION_KEYS=new,old`), restart, run `python manage.py rotate_payment_keys`, then remove the old key
and restart again. Database encryption does not undo an old leak, so after a leak also issue new credentials at the
gateway.

Sandbox gateways are refused unless `PAYMENT_SANDBOX_ALLOWED=True` (default: the value of `DEBUG`).

## 🔒 Security

- **Login limits** (site, `/panel/`, `/admin/`): after 5 wrong passwords the account + address pair waits 1 minute,
  doubling up to 1 hour; an address is capped at 50 failures per 15 minutes and an account at 50 per hour. Attempts
  are listed in `/admin/` (superusers), kept about 90 days. To unlock someone, delete their rows from
  `accounts_loginevent`.
- **Rich text** (articles, product descriptions, HTML pages) is sanitized when displayed: scripts, event handlers
  and unknown embeds are removed. YouTube, Vimeo, Aparat and Google Maps iframes are allowed.
- **Custom code** (`head_code`, `body_end_code`) can only be changed by superusers; panel changes are logged in
  `/admin/` under *Log entries*.
- **Uploads**: content, size (images 10 MB, videos 100 MB) and dimensions are checked.
- **Not covered yet:** two-factor authentication and new-device e-mails (the latter needs a real e-mail backend).

## 🧪 Testing

```bash
python manage.py compilemessages -l fa -l ar   # required first
python manage.py test
```

> [!NOTE]
> The database user needs the `CREATEDB` permission.

## 🌐 Deployment

- [ ] Set `DEBUG=False` and a fresh `SECRET_KEY`
- [ ] Set `ALLOWED_HOSTS`, `SITE_URL` and `CSRF_TRUSTED_ORIGINS`
- [ ] Enable HTTPS (`BEHIND_PROXY=True` behind Nginx)
- [ ] Run `collectstatic` and `compilemessages`
- [ ] Install and use a WSGI server such as Gunicorn
- [ ] Serve `/static/` and `/media/` from the web server, and never execute anything under `/media/`:
  ```nginx
  location /media/ {
      alias /path/to/project/media/;          # plain files only: no proxy_pass / fastcgi_pass here
      add_header X-Content-Type-Options nosniff always;
      add_header Content-Security-Policy "default-src 'none'; sandbox" always;
  }
  ```
- [ ] Behind Nginx send `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` (login limits need the
  visitor's address; with a CDN in front, configure Nginx's `real_ip` module too)
- [ ] Add `limit_req` on the login URLs in Nginx as a second layer
- [ ] Set `PAYMENT_ENCRYPTION_KEYS`, back up the database, then `migrate`
- [ ] Run `python manage.py check --deploy` and fix any `payments.*` message
- [ ] Configure a real email backend (emails currently print to the console)
- [ ] Turn off sandbox mode, leave `PAYMENT_SANDBOX_ALLOWED` unset and register your domain with the gateway

## 📄 License

The project code is released under the [MIT License](LICENSE).

The storefront design is based on the [NiceShop](https://bootstrapmade.com/niceshop-bootstrap-ecommerce-template/) template by BootstrapMade, which is covered by the [BootstrapMade license](https://bootstrapmade.com/license/), not MIT.

---

<div align="center">

**Built by [Mohamad Reza Qarebaqi](https://github.com/mmrezaqbi)**

⭐ If you find this project useful, consider giving it a star.

</div>