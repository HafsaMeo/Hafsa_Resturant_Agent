# Hafsa Restaurant Agent

A chat assistant built with **Pydantic AI** and **Google Gemini** for Hafsa Restaurant, a demo restaurant in Karachi.
It answers menu questions, takes orders, reserves tables, books events and records complaints.

## Setup (Python 3.10 or newer)

1. Open a terminal in this folder and create a virtual environment:

       python -m venv .venv
       .venv\Scripts\activate          (Windows)
       source .venv/bin/activate       (Mac / Linux)

2. Install: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and paste your key from https://aistudio.google.com/apikey
4. Run one of:

       uvicorn server:app       (website: open http://localhost:8000)
       python cli.py            (chat in the terminal)

5. Tests (no API key needed): `python -m pytest`

## Database

By default records are saved in a local SQLite file. To use **MongoDB**, add one line to `.env`:

    MONGODB_URI=mongodb://localhost:27017

That address is for MongoDB installed on your computer. For the free cloud version (MongoDB Atlas),
paste the connection string from the Atlas "Connect" button. Keep it private, as it holds your password.
Records appear in the `hafsa_restaurant` database. The menu stays in `data/knowledge_base.md`.

## Tools

| Tool | What it does |
|---|---|
| search_menu | Finds dishes and prices |
| prepare_order, confirm_order | Prices an order, then places it after the customer says yes |
| order_status, cancel_order | Tracks or cancels an order (ID + phone) |
| check_availability, reserve_table, cancel_reservation | Table reservations |
| book_event | Parties and events of 21 to 700 guests |
| file_complaint, complaint_status | Complaints with a ticket ID |

## Project layout

    data/knowledge_base.md   menu, restaurant details, policies
    app/config.py            business rules (fees, hours, limits)
    app/menu.py              reads the menu from the knowledge base
    app/services.py          rules for orders, bookings, complaints
    app/db.py                SQLite or MongoDB storage
    app/agent.py             agent instructions and tools
    server.py, static/       website and its API
    cli.py                   terminal chat
    tests/                   automated tests

## Try these

- "Chicken karahi ki price kya hai?"
- "2 Zinger burgers for delivery to DHA Phase 6"
- "Table for 4 tomorrow at 9pm"
- "I want to book a birthday party for 50 people next week"
- "My order was late, I want to complain"

## Important

- The restaurant is a demo. The dishes and prices are based on public listings of Saltanat Restaurant, Karachi.
- Phone number, delivery fee, limits and policies are **sample values**.
- This is a student project. Orders are only saved locally; no restaurant receives them.
- On Gemini's free tier, Google may use your messages to improve its products, so test with fake details.
