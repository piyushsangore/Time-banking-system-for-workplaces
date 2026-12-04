# 🚀 Workplace Time Banking & Skill Exchange System

A full-stack web application that enables employees within an organization to exchange skills and assistance using a time-based credit system instead of money.

This system promotes collaboration, efficient skill utilization, and peer-to-peer support by allowing users to post tasks and earn credits by helping others.

## 📌 Overview

Modern workplaces often face inefficiencies in internal collaboration, where employees struggle to find help for small but important tasks. Traditional systems lack a structured way to exchange skills and time fairly.

This project introduces a Workplace Time Banking System that:

- Enables employees to post tasks with credit incentives  
- Allows others to accept and complete tasks  
- Maintains a fair credit-based exchange economy  
- Handles tasks through live, accepted, completed, expired, cancelled, and incomplete states

The system ensures transparency, accountability, and efficient collaboration within an organization.

## 🎯 Key Features

### 🔐 User Authentication
- Secure user registration and login system  
- Password hashing using bcrypt
- New users receive 10 initial credits  

### 💰 Credit-Based Economy
- Users must have sufficient credits to post tasks  
- Posting reserves credits. Completion pays the helper, and cancellation, expiry, or incomplete settlement refunds the creator.
- Prevents misuse and ensures fairness  

### 📝 Task Management
Users can create tasks with:
- Title  
- Description  
- Credits  
- Deadline  
- Duration  

Tasks are dynamically managed based on status.

### 🔍 Smart Task Filtering
Only shows tasks that are:
- Not accepted  
- Not expired  
- Not created by the current user  

### 🤝 Task Acceptance & Completion
- Users can accept available tasks  
- Task creator marks completion  
- Automatic credit transfer occurs  

### ⏳ Task Cancellation and Expiry
- Creators can cancel a live task and receive its reserved credits back.
- The worker expires and refunds overdue live tasks.
- Overdue accepted tasks stay accepted until the creator completes them or marks them incomplete. Marking incomplete refunds the creator without paying the helper.

## 🏗️ System Architecture

The system follows a modular client-server architecture:

- User Interface (Frontend)  
- Flask Backend (Routing & Logic)  
- MongoDB Database (Data Storage)  

Flow:
- User Authentication → Dashboard  
- Task Creation → Database Storage  
- Task Browsing → Filtering Logic  
- Task Acceptance → Status Update  
- Task Completion → Credit Transfer  

Ensures:
- Scalability  
- Maintainability  
- Clear separation of concerns  

## ⚙️ Methodology

### 1️⃣ User Registration & Initialization
User registers with email and password.  
System assigns:

```python
credits = 10
```

2️⃣ Task Creation

User submits task details.
System validates:

user_credits >= task_credits
Posting deducts and reserves the offered credits in the task creation transaction.

Task is stored with status:

live
3️⃣ Task Discovery

System filters tasks based on:

Availability
Deadline validity
Ownership
4️⃣ Task Acceptance

Task is assigned to another user.

live → accepted
5️⃣ Task Completion & Credit Transfer
acceptor.credits += task.credits
accepted → completed
6️⃣ Task Expiry Handling
The worker marks overdue live tasks expired and refunds their creators in the same transaction.
🖥️ Tech Stack
🔹 Backend
Python
Flask
🔹 Frontend
HTML5
CSS3
Bootstrap
JavaScript
🔹 Database
MongoDB Atlas
🔹 Security
bcrypt password hashing
📊 System Highlights
⚡ Real-time task updates
💰 Fair credit-based exchange system
🔄 Complete task lifecycle management
⏳ Automated expiry handling
📉 Reduces dependency on centralized task allocation

✔ Encourages collaboration
✔ Improves productivity
✔ Promotes skill sharing

📁 Project Structure
timebank-system/
│
├── app.py
├── config.py
│
├── database/
│   └── mongodb.py
│
├── models/
│   ├── user_model.py
│   └── task_model.py
│
├── routes/
│   ├── auth_routes.py
│   └── task_routes.py
│
├── templates/
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── post_task.html
│   ├── browse_tasks.html
│   └── my_tasks.html
│
├── static/
│   ├── css/
│   └── js/
│
├── requirements.txt
└── README.md
🚀 How to Run
git clone https://github.com/your-username/timebank-system.git
cd timebank-system
pip install -r requirements.txt
python app.py

Open:

http://127.0.0.1:5000/

### Run the deadline worker on Windows

Start Flask and the worker in separate PowerShell windows from the repository root. Both use the local `.env` and require a transaction-capable MongoDB deployment. The commands select `timebank_db` in each window to override any inherited database name. Use an Atlas credential granted `readWrite` on `timebank_db` only. If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` in that window first.

```powershell
# Flask window
. .\.venv\Scripts\Activate.ps1
$env:MONGO_DB_NAME = 'timebank_db'
python -m pip install -r requirements.txt
python app.py

# Separate worker window
. .\.venv\Scripts\Activate.ps1
$env:MONGO_DB_NAME = 'timebank_db'
python expiry_worker.py --interval 60
```

The worker handles up to 50 overdue live tasks per pass. It runs a pass immediately on startup and handles the remaining backlog at the configured interval. Use `python expiry_worker.py --once` for one pass. Use Ctrl+C in each window to stop its process, then `deactivate`. Browse and acceptance enforce the deadline while the worker is offline.

### Initialize credit history

Point the shell at the intended database, then run `python -m flask --app app init-credit-history` once per database. It creates the history pagination index and is safe to rerun. MongoDB creates the ledger collection on the first write if needed, and its built-in unique `_id` index protects event identity. The command needs permission to create an index. It does not backfill records or change balances.

Open **Credit History** from the dashboard or My Tasks. The available balance includes activity before tracking began. The history shows verified movements recorded since tracking began, so a refund or payout can appear for a task whose original reservation predates the ledger.

Browse only lists unassigned tasks by other users with future deadlines. For local testing, post as one account and browse as a second account. Production HTTPS deployments should set `SESSION_COOKIE_SECURE=1`; local HTTP can use the default.

New deadlines use the browser's offset at the selected time and are stored as UTC. Task lists display the viewer's local time with a timezone label and a UTC fallback. The form rejects a time skipped by a daylight-saving change. When an hour repeats, the browser uses the earlier occurrence. Existing BSON dates keep their stored UTC instant. Their original timezone was never recorded, so values entered as local time under the old code may be offset from what the creator intended. Records with missing or malformed deadlines need review.

To run automated tests against a local test replica set, set `TIMEBANK_TEST_MONGO_URI` to its loopback URI and run `python -m unittest discover -s tests -v`. The tests create and clean up a separate database.

🔒 Security & Best Practices
Passwords stored using hashing (not plain text)
Sensitive files excluded via .gitignore
Modular architecture for scalability
Clean separation of backend logic and frontend
🔮 Future Scope
🔔 Notification system
📜 Credit transaction history
🏷️ Skill-based task filtering
📱 Mobile responsive UI
🌐 Cloud deployment (AWS / Render)
🎓 Academic Context

Developed as part of the Software Engineering curriculum, focusing on:

System Design
Database Modeling
Full-Stack Development
Real-world Problem Solving
👨‍💻 Author

Piyush Sangore

⭐ Support

If you found this project useful:

⭐ Star the repository
📢 Share with others
💼 Add it to your portfolio
