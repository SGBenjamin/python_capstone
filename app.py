# Import the packages used to read the UOB PDF and build the dashboard.
import io
import re
from decimal import Decimal
from datetime import date, timedelta

import plotly.express as px
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PdfReadError

# Give the page a clear title and use the full browser width.
st.set_page_config(page_title="Monthly Finance Dashboard", layout="wide")
st.title("Monthly Finance Dashboard")
st.write("Upload a UOB passbook statement PDF to view debit-card transactions.")
st.caption("This presentation POC supports UOB passbook statements only.")
st.caption("The statement provides transaction dates but not transaction times.")

# Ask the user to upload the UOB statement PDF.
uploaded_pdf = st.file_uploader("Choose a UOB statement PDF", type=["pdf"])

# Read the uploaded PDF and show an understandable message if it cannot be opened.
if uploaded_pdf is not None:
    try:
        pdf_reader = PdfReader(io.BytesIO(uploaded_pdf.getvalue()))
    except PdfReadError:
        st.error("This PDF could not be read. Please choose a valid UOB statement PDF.")
    else:
        # Stop with a clear message if the PDF requires a password.
        if pdf_reader.is_encrypted:
            st.error("This PDF is password-protected. Upload an unlocked copy of the statement.")
        else:
            # Prepare transaction data and month names for the summaries.
            transaction_summary_rows = []
            unreadable_transaction_count = 0
            unreadable_transaction_date_count = 0
            uob_statement_header_found = False
            statement_year = None
            month_number_by_name = {
                "Jan": 1,
                "Feb": 2,
                "Mar": 3,
                "Apr": 4,
                "May": 5,
                "Jun": 6,
                "Jul": 7,
                "Aug": 8,
                "Sep": 9,
                "Oct": 10,
                "Nov": 11,
                "Dec": 12,
            }
            month_names = [
                "Jan",
                "Feb",
                "Mar",
                "Apr",
                "May",
                "Jun",
                "Jul",
                "Aug",
                "Sep",
                "Oct",
                "Nov",
                "Dec",
            ]
            weekday_names = [
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            ]

            # Read each page and look for UOB debit-card transaction entries.
            for statement_page in pdf_reader.pages:
                page_text = statement_page.extract_text(extraction_mode="layout")

                # Skip a page when it contains no readable text.
                if page_text is None:
                    continue

                # Remember whether this page has the expected UOB section.
                if "Debit Card Transaction Details" in page_text:
                    uob_statement_header_found = True

                # Read the year from the UOB statement period for weekday calculation.
                statement_year_match = re.search(
                    r"Period:\s+\d{1,2}\s+[A-Za-z]{3}\s+(\d{4})",
                    page_text,
                )

                if statement_year_match is not None:
                    statement_year = int(statement_year_match.group(1))

                page_lines = page_text.splitlines()
                pending_transaction_row = None
                pending_detail_line_count = 0

                # Start a transaction row when a UOB debit-card entry is found.
                for page_line in page_lines:
                    clean_line = re.sub(r"\s+", " ", page_line).strip()

                    # Find the date and amount on each UOB debit-card entry.
                    if "Misc DR-Debit Card" in clean_line:
                        transaction_date_match = re.search(
                            r"\b\d{1,2}\s+[A-Za-z]{3}\b",
                            clean_line,
                        )
                        transaction_amount_match = re.search(
                            r"-?\d[\d,]*\.\d{2}",
                            clean_line,
                        )

                        # Keep the transaction date, or explain when it is missing.
                        if transaction_date_match is not None:
                            transaction_date = transaction_date_match.group(0)
                        else:
                            transaction_date = "Date not found"
                            unreadable_transaction_date_count += 1

                        # Keep the transaction amount, or record that it needs checking.
                        if transaction_amount_match is not None:
                            transaction_amount = transaction_amount_match.group(0)
                        else:
                            transaction_amount = "Amount not found"
                            unreadable_transaction_count += 1

                        transaction_summary_row = {
                            "Date (time not provided)": transaction_date,
                            "Merchant": "Merchant details not found",
                            "Transaction value": transaction_amount,
                            "Type": "Expense",
                        }
                        transaction_summary_rows.append(transaction_summary_row)
                        pending_transaction_row = transaction_summary_row
                        pending_detail_line_count = 0

                    # Attach the following merchant description to the current entry.
                    elif pending_transaction_row is not None and clean_line != "":
                        pending_detail_line_count += 1

                        # Stop checking lines that are too far from the transaction.
                        if pending_detail_line_count > 5:
                            pending_transaction_row = None
                            continue

                        # Look for the amount if it was not on the transaction line.
                        if pending_transaction_row["Transaction value"] == "Amount not found":
                            transaction_amount_match = re.search(
                                r"-?\d[\d,]*\.\d{2}",
                                clean_line,
                            )

                            if transaction_amount_match is not None:
                                pending_transaction_row["Transaction value"] = (
                                    transaction_amount_match.group(0)
                                )
                                unreadable_transaction_count -= 1

                        # Skip a second date line that contains transaction reference details.
                        date_reference_match = re.match(
                            r"^\d{1,2}\s+[A-Za-z]{3}\b",
                            clean_line,
                        )

                        # Ignore a repeated date line that contains reference details.
                        if date_reference_match is not None:
                            continue

                        amount_only_match = re.fullmatch(
                            r"(?:[A-Za-z]{1,3}\$?\s*)?-?\d[\d,]*\.\d{2}",
                            clean_line,
                        )

                        # Do not mistake a standalone amount line for the merchant.
                        if amount_only_match is not None:
                            continue

                        # Keep the merchant description and remove long reference numbers.
                        merchant_details = re.sub(r"\b\d{4,}\b", "", clean_line)
                        merchant_details = re.sub(r"\s+", " ", merchant_details)
                        merchant_details = merchant_details.strip(" -")

                        if (
                            pending_transaction_row["Merchant"]
                            == "Merchant details not found"
                            and re.search(r"[A-Za-z]", merchant_details) is not None
                        ):
                            pending_transaction_row["Merchant"] = merchant_details

            # Explain when the PDF is not the supported UOB statement format.
            if not uob_statement_header_found:
                st.error(
                    "This PDF does not contain the UOB debit-card statement section "
                    "supported by this presentation POC."
                )
            elif len(transaction_summary_rows) == 0:
                st.error("No UOB debit-card transactions were found in this PDF.")
            else:
                # Explain when the PDF does not provide a year for weekday calculation.
                if statement_year is None:
                    st.warning(
                        "The statement year could not be read, so weekday names are unavailable."
                    )

                # Warn the user when transaction details need to be checked.
                if unreadable_transaction_count > 0:
                    st.warning(
                        str(unreadable_transaction_count)
                        + " transaction amount(s) could not be read from the PDF."
                    )

                if unreadable_transaction_date_count > 0:
                    st.warning(
                        str(unreadable_transaction_date_count)
                        + " transaction date(s) could not be read from the PDF."
                    )

                merchant_not_found_count = 0

                for transaction_summary_row in transaction_summary_rows:
                    if transaction_summary_row["Merchant"] == "Merchant details not found":
                        merchant_not_found_count += 1

                if merchant_not_found_count > 0:
                    st.warning(
                        str(merchant_not_found_count)
                        + " merchant description(s) could not be read from the PDF."
                    )

                # Explain that this UOB section contains expenses, not account deposits.
                st.info(
                    "This UOB debit-card section lists expenses only; it does not show deposits."
                )

                # Add transaction counts and exact amounts together for each readable date.
                daily_total_by_date = {}
                daily_transaction_count_by_date = {}
                daily_date_value_by_date = {}
                weekly_total_by_week_start = {}

                for transaction_summary_row in transaction_summary_rows:
                    transaction_amount_text = transaction_summary_row["Transaction value"]

                    if transaction_amount_text == "Amount not found":
                        continue

                    transaction_date = transaction_summary_row["Date (time not provided)"]

                    if transaction_date == "Date not found":
                        continue

                    transaction_amount = Decimal(transaction_amount_text.replace(",", ""))

                    if transaction_date in daily_total_by_date:
                        daily_total_by_date[transaction_date] += transaction_amount
                        daily_transaction_count_by_date[transaction_date] += 1
                    else:
                        daily_total_by_date[transaction_date] = transaction_amount
                        daily_transaction_count_by_date[transaction_date] = 1

                    # Group the transaction total into a Monday-to-Sunday week.
                    date_parts = transaction_date.split()

                    if (
                        statement_year is not None
                        and len(date_parts) == 2
                        and date_parts[0].isdigit()
                        and date_parts[1] in month_number_by_name
                    ):
                        transaction_date_value = date(
                            statement_year,
                            month_number_by_name[date_parts[1]],
                            int(date_parts[0]),
                        )
                        daily_date_value_by_date[transaction_date] = transaction_date_value
                        week_start_date = transaction_date_value - timedelta(
                            days=transaction_date_value.weekday()
                        )

                        if week_start_date in weekly_total_by_week_start:
                            weekly_total_by_week_start[week_start_date] += transaction_amount
                        else:
                            weekly_total_by_week_start[week_start_date] = transaction_amount

                # Turn the daily totals into rows and calculate each weekday.
                daily_summary_rows = []

                for transaction_date in daily_total_by_date:
                    weekday_name = "Unavailable"

                    if transaction_date in daily_date_value_by_date:
                        transaction_date_value = daily_date_value_by_date[transaction_date]
                        weekday_name = weekday_names[transaction_date_value.weekday()]

                    daily_summary_row = {
                        "Date": transaction_date,
                        "Day of week": weekday_name,
                        "Transactions": daily_transaction_count_by_date[transaction_date],
                        "Daily transaction value": format(
                            daily_total_by_date[transaction_date],
                            ",.2f",
                        ),
                    }
                    daily_summary_rows.append(daily_summary_row)

                # Prepare numeric daily totals for the bar chart.
                daily_bar_chart_data = {
                    "Date": [],
                    "Daily transaction value": [],
                }

                for daily_summary_row in daily_summary_rows:
                    chart_date_label = (
                        daily_summary_row["Date"]
                        + " ("
                        + daily_summary_row["Day of week"]
                        + ")"
                    )
                    daily_bar_chart_data["Date"].append(chart_date_label)
                    daily_bar_chart_data["Daily transaction value"].append(
                        float(daily_total_by_date[daily_summary_row["Date"]])
                    )

                # Prepare weekly totals for the weekly pie chart.
                weekly_pie_chart_data = {
                    "Week": [],
                    "Weekly transaction value": [],
                }

                for week_start_date in weekly_total_by_week_start:
                    week_end_date = week_start_date + timedelta(days=6)
                    week_start_label = (
                        str(week_start_date.day)
                        + " "
                        + month_names[week_start_date.month - 1]
                    )
                    week_end_label = (
                        str(week_end_date.day)
                        + " "
                        + month_names[week_end_date.month - 1]
                    )
                    week_label = week_start_label + " - " + week_end_label
                    weekly_pie_chart_data["Week"].append(week_label)
                    weekly_pie_chart_data["Weekly transaction value"].append(
                        float(weekly_total_by_week_start[week_start_date])
                    )

                # Place the daily and transaction summaries beside each other.
                daily_summary_column, transaction_summary_column = st.columns([1, 2])

                # Show each date's transaction count and total value on the left.
                with daily_summary_column:
                    st.subheader("Daily summary")
                    st.dataframe(
                        daily_summary_rows,
                        width="stretch",
                        hide_index=True,
                    )

                # Show the detailed transaction list to the right.
                with transaction_summary_column:
                    st.subheader("Transaction summary")
                    st.dataframe(
                        transaction_summary_rows,
                        width="stretch",
                        hide_index=True,
                    )

                # Place the daily bar chart and weekly pie chart below the tables.
                daily_bar_chart_column, weekly_pie_chart_column = st.columns(2)

                # Show a bar for each day's total transaction value.
                with daily_bar_chart_column:
                    st.subheader("Daily transaction value")

                    if len(daily_bar_chart_data["Date"]) > 0:
                        daily_transaction_bar_chart = px.bar(
                            data_frame=daily_bar_chart_data,
                            x="Date",
                            y="Daily transaction value",
                        )
                        st.plotly_chart(daily_transaction_bar_chart, width="stretch")
                    else:
                        st.info("The daily chart is unavailable because no dates could be read.")

                # Show each week's share of the monthly transaction value.
                with weekly_pie_chart_column:
                    st.subheader("Weekly transaction value")

                    if len(weekly_pie_chart_data["Week"]) > 0:
                        weekly_transaction_pie_chart = px.pie(
                            data_frame=weekly_pie_chart_data,
                            names="Week",
                            values="Weekly transaction value",
                        )
                        st.plotly_chart(weekly_transaction_pie_chart, width="stretch")
                        st.caption(
                            "Weeks run Monday to Sunday; totals include this statement month only."
                        )
                    else:
                        st.info(
                            "Weekly totals are unavailable because transaction dates could not be read."
                        )
