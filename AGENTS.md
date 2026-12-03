# Time Banking System – Development Guidelines

## Technology Stack

- Backend: Python and Flask
- Database: MongoDB Atlas
- Frontend: HTML, CSS, Bootstrap and JavaScript
- Development environment: Windows, PowerShell, Python 3.12 and .venv

## Development Rules

1. Never directly modify the main branch.
2. Work on development or an approved feature branch.
3. Analyze existing functionality before modifying code.
4. Preserve backward compatibility wherever possible.
5. Do not remove working features without approval.
6. Follow clean coding practices and maintain modular architecture.
7. Explain important changes in simple technical language.
8. Do not expose credentials, environment variables or secret keys.
9. Never commit virtual environments or confidential files.
10. Use a separate test database for destructive or integration tests.
11. Test modified functionality before declaring a task complete.
12. Never push, merge or deploy without explicit user approval.
13. Avoid unnecessary dependencies and major architectural changes.
14. Report failed tests and unresolved issues honestly.

## Workflow

For every substantial task:

1. Inspect the relevant source files.
2. Explain the existing implementation.
3. Propose an implementation plan.
4. Obtain approval.
5. Implement the approved changes.
6. Run relevant tests.
7. Show modified files and summarize the Git diff.
8. Explain how to manually verify the changes.

## Core Business Rules

- Maintain secure user authentication.
- Protect user credit balances.
- Prevent duplicate credit transfers.
- Validate task ownership and permissions.
- Preserve accurate task lifecycle states.
- Maintain database consistency.
- Never modify production database records during testing.