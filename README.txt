Monthly Finance Dashboard

The app reads UOB passbook statement PDFs with debit-card transactions and has
experimental support for scanned DBS statements using local OCR. OCR runs on your
computer; the statement is not sent to an online OCR service.

The UOB statement has transaction dates but no transaction times, so the app does
not make up a time. The daily summary includes the weekday, transaction count, and
total. The daily summary is on the left and the detailed transaction summary is on
the right. Below them, a bar chart shows daily transaction values and a pie chart
shows weekly totals. Weeks run Monday to Sunday, and totals include this statement
month only.

For DBS, check every extracted transaction against the original PDF. Some OCR
details may be missed. Transaction amount lines are used to keep wrapped
descriptions together. If a transaction date cannot be read, the transaction stays
in the detailed table but is left out of daily and weekly totals; the app shows a
warning. The app highlights deposits only when the statement clearly shows a
salary, deposit, incoming transfer, or credit. Transfers with an unclear direction
are marked "Needs review" and are not assumed to be deposits.

Setup and run

This project was created directly in VS Code, so there is no zip file to unzip.
The app files are in C:\pythoncourse\apps\python_capstone.

1. Before installing packages or running the app, open Command Prompt and type
   exactly: activate
   Check that (venv_py312) appears at the start of the command line.
2. In that activated Command Prompt, go to
   C:\pythoncourse\apps\python_capstone by typing:
   cd /d C:\pythoncourse\apps\python_capstone
3. From C:\pythoncourse\apps\python_capstone, install the app and OCR packages
   inside the active environment by typing:
   python -m pip install -r requirements.txt
4. Start the app from C:\pythoncourse\apps\python_capstone by typing:
   python -m streamlit run app.py
5. Open the local web address shown in Command Prompt, usually
   http://localhost:8501, in your browser.
6. In the app, select UOB or DBS and upload the matching statement PDF from
   C:\pythoncourse\apps\python_capstone.
