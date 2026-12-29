# 🏦 NavyBank ATM – Django Banking System

A web-based ATM Banking Management System built using **Python and Django**. NavyBank ATM simulates basic banking operations, allowing customers to manage their accounts and perform transactions through a simple web interface.

> **Note:** This is an educational ATM simulation project. No real money or banking transactions are involved.

---

## 🚀 Features

### 👤 Customer Features
- Customer registration and account creation.
- Secure login using account number and PIN.
- Check account balance.
- Deposit money into an account.
- Withdraw money from an account.
- Transfer money between accounts.
- Change account PIN.
- View transaction operations.
- Automatic account locking after three incorrect PIN attempts.

### 🛡️ Admin Features
- Custom administrator dashboard.
- Create and manage customer accounts.
- Block and unblock customer accounts.
- Manage banking users.
- Administrative access control.

### 💳 Banking Rules
- Daily withdrawal limit: ₹20,000.
- Account locks after three incorrect PIN attempts.
- Invalid transaction amounts are rejected.
- Withdrawals exceeding the available balance are not allowed.
- Transfers update the respective account balances.

---

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Django | Web framework |
| SQLite3 | Database |
| HTML5 | Web page structure |
| CSS3 | Styling |
| JavaScript | Frontend interactions |
| Bootstrap | Responsive UI |

---

## 📂 Project Structure

```text
ATM-project/
│
├── atm/
│   └── Customer ATM application
│
├── bank/
│   └── Banking application and configuration
│
├── static/
│   └── CSS, JavaScript and static assets
│
├── templates/
│   └── HTML templates
│
├── .env.example
├── .gitignore
├── db.sqlite3
├── manage.py
├── requirements.txt
└── README.md
```

---

## ⚙️ Installation and Setup

Follow these steps to run the project locally.

### 1. Clone the Repository

```bash
git clone https://github.com/abhishek7400/ATM-project.git
```

### 2. Navigate to the Project Directory

```bash
cd ATM-project
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

### 4. Activate the Virtual Environment

**Windows:**

```bash
venv\Scripts\activate
```

**macOS / Linux:**

```bash
source venv/bin/activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Apply Database Migrations

```bash
python manage.py migrate
```

### 7. Seed the Database

```bash
python manage.py seed
```

### 8. Run the Development Server

```bash
python manage.py runserver
```

Open your browser and visit:

```text
http://127.0.0.1:8000/
```

---

## 🔐 Demo Login Credentials

Use the following credentials to explore the application.

### Customer Login

| Account Number | PIN |
|---|---|
| 1000000001 | 1234 |
| 1000000002 | 5678 |

### Admin Login

| Username | Password |
|---|---|
| admin | Admin@123 |

**Admin Login URL:**

```text
http://127.0.0.1:8000/admin/login/
```

> ⚠️ These are development demo credentials. Change or disable them before deploying the application.

---

## 🧪 Testing

Run the Django test suite using:

```bash
python manage.py test
```

### Test Cases Covered

- Customer registration.
- PIN change functionality.
- Deposit and withdrawal operations.
- Account balance updates.
- Money transfer between accounts.
- Invalid transaction amount validation.
- Insufficient balance validation.
- Daily withdrawal limit validation.
- Account locking after three incorrect PIN attempts.
- Admin account creation and blocking.
- CSRF protection.

---

## 🔒 Security Considerations

For production deployment:

- Use a strong and private Django `SECRET_KEY`.
- Set `DEBUG=False`.
- Configure `ALLOWED_HOSTS`.
- Enable HTTPS.
- Protect customer credentials and sensitive information.
- Configure secure session and cookie settings.
- Serve static files using an appropriate production setup.
- Never use the demo credentials in a production environment.

---

## 🎯 Project Objective

The main objective of this project is to demonstrate how a banking and ATM management system can be developed using Python and Django.

It provides practical experience with:

- Django application development.
- Database management.
- Authentication and authorization.
- CRUD operations.
- Banking transaction logic.
- Form validation.
- Session management.
- Admin dashboard development.

---

## 👨‍💻 Author

**Abhishek**

GitHub: [@abhishek7400](https://github.com/abhishek7400)

Project Repository: [ATM-project](https://github.com/abhishek7400/ATM-project)

---

## ⭐ Support

If you find this project useful, please consider giving it a **Star ⭐** on GitHub.

Contributions, suggestions, and feedback are always welcome!

---

**Made with ❤️ using Python and Django.**
