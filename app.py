# Import the packages used to read bank statements and build the dashboard.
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
st.write("Choose your bank and upload a monthly statement PDF.")

# Let the user choose the bank format used to read the statement.
selected_bank = st.selectbox("Choose your bank", ["UOB", "DBS"])
uploaded_pdf = st.file_uploader("Choose a statement PDF", type=["pdf"])

# Explain how the selected bank's statement will be read.
if selected_bank == "UOB":
    st.caption("UOB support is for passbook statements with debit-card transactions.")
    st.caption("The UOB statement provides transaction dates but not transaction times.")
else:
    st.caption("DBS support is experimental and uses OCR on your computer.")
    st.caption("Please check the extracted dates, descriptions, amounts, and deposit labels.")

# Read the uploaded PDF and show an understandable message if it cannot be opened.
if uploaded_pdf is not None:
    try:
        pdf_reader = PdfReader(io.BytesIO(uploaded_pdf.getvalue()))
    except PdfReadError:
        st.error("This PDF could not be read. Please choose a valid statement PDF.")
    else:
        # Stop with a clear message if the PDF requires a password.
        if pdf_reader.is_encrypted:
            st.error("This PDF is password-protected. Upload an unlocked copy of the statement.")
        else:
            # Prepare transaction data and month names for both bank formats.
            transaction_summary_rows = []
            unreadable_transaction_count = 0
            unreadable_transaction_date_count = 0
            statement_format_found = False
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

            # Read UOB's selectable PDF text and collect debit-card transactions.
            if selected_bank == "UOB":
                for statement_page in pdf_reader.pages:
                    page_text = statement_page.extract_text(extraction_mode="layout")

                    # Skip a page when it contains no readable text.
                    if page_text is None:
                        continue

                    # Remember whether this page has the expected UOB section.
                    if "Debit Card Transaction Details" in page_text:
                        statement_format_found = True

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

                    # Read each line and start a row when a debit-card entry is found.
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

                            # Keep the amount, or record that it needs checking.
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

            # Read image-based DBS statements with OCR that runs on this computer.
            else:
                import pypdfium2 as pdfium
                from rapidocr import RapidOCR

                dbs_pdf = pdfium.PdfDocument(uploaded_pdf.getvalue())
                rapidocr_engine = RapidOCR()
                dbs_page_count = len(dbs_pdf)

                # Render each DBS page as an image and recognize its printed text.
                for page_index in range(dbs_page_count):
                    dbs_page = dbs_pdf[page_index]
                    rendered_page = dbs_page.render(scale=2)
                    page_image = rendered_page.to_pil()
                    page_width = page_image.width
                    page_height = page_image.height
                    ocr_result = rapidocr_engine(page_image)

                    # Skip a page when OCR finds no text boxes.
                    if (
                        ocr_result is None
                        or ocr_result.txts is None
                        or ocr_result.boxes is None
                    ):
                        continue

                    page_ocr_rows = []

                    # Keep each recognized line with its position on the page.
                    for ocr_index in range(len(ocr_result.txts)):
                        ocr_line = ocr_result.txts[ocr_index]
                        ocr_box = ocr_result.boxes[ocr_index]
                        center_x = (
                            ocr_box[0][0]
                            + ocr_box[1][0]
                            + ocr_box[2][0]
                            + ocr_box[3][0]
                        ) / 4
                        center_y = (
                            ocr_box[0][1]
                            + ocr_box[1][1]
                            + ocr_box[2][1]
                            + ocr_box[3][1]
                        ) / 4
                        normalized_y = center_y / page_height
                        normalized_x = center_x / page_width
                        page_ocr_rows.append((normalized_y, normalized_x, ocr_line))

                    # Put the recognized lines in top-to-bottom reading order.
                    page_ocr_rows.sort()
                    page_date_rows = []
                    page_amount_rows = []
                    page_marker_rows = []

                    # Find date, amount, and transaction-label lines on this page.
                    for ocr_row in page_ocr_rows:
                        normalized_y = ocr_row[0]
                        normalized_x = ocr_row[1]
                        ocr_line = ocr_row[2]
                        upper_ocr_line = ocr_line.upper()
                        year_match = re.search(r"\b20\d{2}\b", ocr_line)

                        # Remember a year printed anywhere in the DBS statement.
                        if year_match is not None:
                            statement_year = int(year_match.group(0))

                        # Read a date with a day, month name, and optional year.
                        full_date_match = re.search(
                            r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
                            r"\s+(20\d{2})\b",
                            ocr_line,
                            re.IGNORECASE,
                        )
                        short_date_match = re.search(
                            r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b",
                            ocr_line,
                            re.IGNORECASE,
                        )
                        numeric_date_match = re.search(
                            r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b",
                            ocr_line,
                        )

                        # Save dates from the statement's left-hand date column.
                        if normalized_x < 0.30 and full_date_match is not None:
                            date_day = int(full_date_match.group(1))
                            date_month = full_date_match.group(2).title()
                            statement_year = int(full_date_match.group(3))
                            date_label = str(date_day) + " " + date_month
                            page_date_rows.append((normalized_y, date_label, ocr_line))
                        elif normalized_x < 0.30 and numeric_date_match is not None:
                            date_day = int(numeric_date_match.group(1))
                            date_month_number = int(numeric_date_match.group(2))
                            statement_year = int(numeric_date_match.group(3))

                            if 1 <= date_month_number <= 12:
                                date_month = month_names[date_month_number - 1]
                                date_label = str(date_day) + " " + date_month
                                page_date_rows.append((normalized_y, date_label, ocr_line))
                        elif normalized_x < 0.30 and short_date_match is not None:
                            date_day = int(short_date_match.group(1))
                            date_month = short_date_match.group(2).title()
                            date_label = str(date_day) + " " + date_month
                            page_date_rows.append((normalized_y, date_label, ocr_line))

                        # Read amounts from the right-hand transaction amount column.
                        if normalized_x > 0.65:
                            amount_match = re.search(r"-?\d[\d,]*\.\d{2}", ocr_line)

                            if amount_match is not None:
                                amount_text = amount_match.group(0)
                                page_amount_rows.append(
                                    (normalized_y, amount_text, ocr_line)
                                )

                        # Recognize the transaction types shown in the DBS sample.
                        transaction_category = None

                        if "CASH WITHDRAWAL" in upper_ocr_line:
                            transaction_category = "Cash withdrawal"
                        elif "CASH DEPOSIT" in upper_ocr_line:
                            transaction_category = "Cash deposit"
                        elif "SALARY" in upper_ocr_line:
                            transaction_category = "Salary"
                        elif "FUNDS TRANSFER" in upper_ocr_line:
                            transaction_category = "Funds transfer"
                        elif "PAYNOW" in upper_ocr_line or "PAY NOW" in upper_ocr_line:
                            transaction_category = "PayNow transfer"
                        elif "INTEREST" in upper_ocr_line:
                            transaction_category = "Interest"

                        # Keep transaction labels from the description area.
                        if transaction_category is not None and normalized_x < 0.70:
                            page_marker_rows.append(
                                (normalized_y, normalized_x, transaction_category, ocr_line)
                            )

                    # Check for transaction labels that do not have a nearby amount.
                    for marker_row in page_marker_rows:
                        marker_y = marker_row[0]
                        nearby_amount_found = False

                        for amount_row in page_amount_rows:
                            if abs(marker_y - amount_row[0]) <= 0.06:
                                nearby_amount_found = True

                        if not nearby_amount_found:
                            unreadable_transaction_count += 1

                    # Use each recognized amount as one transaction anchor.
                    page_amount_rows.sort()

                    for amount_index in range(len(page_amount_rows)):
                        amount_y = page_amount_rows[amount_index][0]
                        transaction_amount = page_amount_rows[amount_index][1]
                        amount_context = page_amount_rows[amount_index][2].upper()
                        merchant_detail_parts = []

                        # Use the space between amount rows to group description lines.
                        if amount_index == 0:
                            transaction_block_top = 0
                        else:
                            previous_amount_y = page_amount_rows[amount_index - 1][0]
                            transaction_block_top = (previous_amount_y + amount_y) / 2

                        if amount_index == len(page_amount_rows) - 1:
                            transaction_block_bottom = 1
                        else:
                            next_amount_y = page_amount_rows[amount_index + 1][0]
                            transaction_block_bottom = (amount_y + next_amount_y) / 2

                        # Keep the text and transaction labels within this amount row.
                        for ocr_row in page_ocr_rows:
                            normalized_y = ocr_row[0]
                            normalized_x = ocr_row[1]
                            ocr_line = ocr_row[2]
                            is_date_line = False

                            for date_row in page_date_rows:
                                if ocr_line == date_row[2]:
                                    is_date_line = True

                            if (
                                normalized_x < 0.70
                                and transaction_block_top <= normalized_y
                                and normalized_y < transaction_block_bottom
                                and not is_date_line
                                and ocr_line not in merchant_detail_parts
                            ):
                                merchant_detail_parts.append(ocr_line)

                        # Join the text lines to make one transaction description.
                        merchant_details = ""

                        for merchant_detail_part in merchant_detail_parts:
                            if merchant_details == "":
                                merchant_details = merchant_detail_part
                            else:
                                merchant_details += " / " + merchant_detail_part

                        if merchant_details == "":
                            merchant_details = "Transaction details not found"

                        # Reuse a nearby date when the statement prints it once for a group.
                        best_date_index = None
                        best_date_distance = 1

                        for date_index in range(len(page_date_rows)):
                            date_distance = abs(
                                page_date_rows[date_index][0] - amount_y
                            )

                            if date_distance < best_date_distance:
                                best_date_distance = date_distance
                                best_date_index = date_index

                        if best_date_index is not None and best_date_distance <= 0.10:
                            transaction_date = page_date_rows[best_date_index][1]
                        else:
                            transaction_date = "Date not found"
                            unreadable_transaction_date_count += 1

                        # Label only deposits whose direction is clear from the statement.
                        direction_text = (merchant_details + " " + amount_context).upper()
                        direction_text = re.sub(r"[^A-Z ]", " ", direction_text)
                        direction_text = re.sub(r"\s+", " ", direction_text)
                        has_from_transfer = (
                            "TRANSFER" in direction_text and " FROM " in direction_text
                        )
                        has_to_transfer = (
                            "TRANSFER" in direction_text and " TO " in direction_text
                        )
                        has_credit_label = (
                            "CREDIT" in direction_text
                            or re.search(r"\bCR\b", direction_text) is not None
                        )
                        has_debit_label = (
                            "DEBIT" in direction_text
                            or re.search(r"\bDR\b", direction_text) is not None
                        )
                        transaction_type = "Needs review"

                        if (
                            "SALARY" in direction_text
                            or "CASH DEPOSIT" in direction_text
                            or "RECEIVED" in direction_text
                        ):
                            transaction_type = "Deposit"
                        elif has_from_transfer and not has_to_transfer:
                            transaction_type = "Deposit"
                        elif has_to_transfer and not has_from_transfer:
                            transaction_type = "Expense"
                        elif has_credit_label and not has_debit_label:
                            transaction_type = "Deposit"
                        elif has_debit_label and not has_credit_label:
                            transaction_type = "Expense"
                        elif "CASH WITHDRAWAL" in direction_text:
                            transaction_type = "Expense"

                        # Keep the extracted transaction for the dashboard and review.
                        transaction_summary_row = {
                            "Date (time not provided)": transaction_date,
                            "Merchant": merchant_details,
                            "Transaction value": transaction_amount,
                            "Type": transaction_type,
                        }
                        transaction_summary_rows.append(transaction_summary_row)

                # Close the PDF document after all its pages have been read.
                dbs_pdf.close()
                statement_format_found = len(transaction_summary_rows) > 0

            # Explain when the PDF does not match the selected bank format.
            if not statement_format_found:
                if selected_bank == "UOB":
                    st.error(
                        "This PDF does not contain the supported UOB debit-card statement section."
                    )
                else:
                    st.error(
                        "No supported transaction rows were recognized in this DBS PDF."
                    )
            elif len(transaction_summary_rows) == 0:
                st.error("No transactions were found in this statement.")
            else:
                # Warn the user when OCR could not read key transaction fields.
                if unreadable_transaction_count > 0:
                    st.warning(
                        str(unreadable_transaction_count)
                        + " transaction amount(s) could not be read and are omitted from totals; "
                        + "check them against the PDF."
                    )

                if unreadable_transaction_date_count > 0:
                    st.warning(
                        str(unreadable_transaction_date_count)
                        + " transaction date(s) could not be read and are omitted from daily and "
                        + "weekly summaries; check them against the PDF."
                    )

                if selected_bank == "DBS":
                    st.warning(
                        "DBS OCR is experimental. Verify every extracted transaction before relying "
                        "on the totals."
                    )

                # Count merchants that the statement reader could not identify.
                merchant_not_found_count = 0

                for transaction_summary_row in transaction_summary_rows:
                    if transaction_summary_row["Merchant"] == "Merchant details not found":
                        merchant_not_found_count += 1

                if merchant_not_found_count > 0:
                    st.warning(
                        str(merchant_not_found_count)
                        + " merchant description(s) could not be read from the PDF."
                    )

                # Collect deposits and transfers whose direction needs a manual check.
                deposit_transaction_rows = []
                review_transaction_count = 0

                for transaction_summary_row in transaction_summary_rows:
                    if transaction_summary_row["Type"] == "Deposit":
                        deposit_transaction_rows.append(transaction_summary_row)
                    elif transaction_summary_row["Type"] == "Needs review":
                        review_transaction_count += 1

                # Highlight clearly identified DBS deposits without guessing transfers.
                if selected_bank == "DBS":
                    st.subheader("Deposits identified")

                    if len(deposit_transaction_rows) > 0:
                        for deposit_transaction_row in deposit_transaction_rows:
                            st.success(
                                deposit_transaction_row["Date (time not provided)"]
                                + " - "
                                + deposit_transaction_row["Merchant"]
                                + " - "
                                + deposit_transaction_row["Transaction value"]
                            )
                    else:
                        st.info(
                            "No deposits were clearly identified. Check transfer rows marked "
                            "'Needs review' against the original statement."
                        )

                    if review_transaction_count > 0:
                        st.warning(
                            str(review_transaction_count)
                            + " transaction(s) have an unclear direction and were not counted as deposits."
                        )
                else:
                    st.info(
                        "The UOB debit-card section lists expenses only; it does not show account deposits."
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
                        st.info("The daily chart is unavailable because no dates were read.")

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
