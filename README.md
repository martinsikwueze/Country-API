# Country Currency & Exchange API

This is a simple RESTful API that provides information about countries, their currencies, and estimated GDP. The data is fetched from external APIs and cached in a local database.

## Features

- Fetches country data from [restcountries.com](https://restcountries.com)
- Fetches currency exchange rates from [open.er-api.com](https://open.er-api.com)
- Caches data in a local SQLite database (with optional MySQL support)
- Provides CRUD operations for country data
- Generates a summary image with key statistics
- Filters and sorts country data

## API Endpoints

### Refresh Data

- **POST** `/countries/refresh`
  - Fetches the latest country and currency data from the external APIs and updates the database.

### Get Countries

- **GET** `/countries`
  - Returns a list of all countries in the database.
  - **Query Parameters:**
    - `region`: Filter by region (e.g., `?region=Africa`)
    - `currency`: Filter by currency code (e.g., `?currency=NGN`)
    - `sort`: Sort by estimated GDP (`gdp_desc` or `gdp_asc`)
  - **Example Response:**

    ```json
    [
      {
        "id": 1,
        "name": "Nigeria",
        "capital": "Abuja",
        "region": "Africa",
        "population": 206139589,
        "currency_code": "NGN",
        "exchange_rate": 1600.23,
        "estimated_gdp": 25767448125.2,
        "flag_url": "https://flagcdn.com/ng.svg",
        "last_refreshed_at": "2025-10-22T18:00:00Z"
      }
    ]
    ```

### Get Country by Name

- **GET** `/countries/<name>`
  - Returns a single country by its name (case-insensitive).
  - **Example Response:**

    ```json
    {
      "id": 1,
      "name": "Nigeria",
      "capital": "Abuja",
      "region": "Africa",
      "population": 206139589,
      "currency_code": "NGN",
      "exchange_rate": 1600.23,
      "estimated_gdp": 25767448125.2,
      "flag_url": "https://flagcdn.com/ng.svg",
      "last_refreshed_at": "2025-10-22T18:00:00Z"
    }
    ```

### Delete Country by Name

- **DELETE** `/countries/<name>`
  - Deletes a country from the database by its name (case-insensitive).

### Get Status

- **GET** `/status`
  - Returns the total number of countries and the last refresh timestamp.
  - **Example Response:**

    ```json
    {
      "total_countries": 250,
      "last_refreshed_at": "2025-10-22T18:00:00Z"
    }
    ```

### Get Summary Image

- **GET** `/countries/image`
  - Returns a PNG image summarizing the country data.

## Installation and Setup

### Prerequisites

- Python 3.x
- pip

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/Country-API.git
cd Country-API
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables

Create a `.env` file in the project root and add the following variables:

```bash
# .env
PORT=5000

# Optional: For MySQL database
# MYSQL_HOST=your_mysql_host
# MYSQL_USER=your_mysql_user
# MYSQL_PASSWORD=your_mysql_password
# MYSQL_DB=your_mysql_db
```

### 5. Initialize the Database

```bash
flask init-db
```

### 6. Run the Application

```bash
flask run
```

The API will be running at `http://127.0.0.1:5000`.

## Dependencies

- Flask
- Flask-SQLAlchemy
- requests
- python-dotenv
- Pillow
- mysql-connector-python

## Environment Variables

- `PORT`: The port on which the application will run (defaults to 5000).
- `MYSQL_HOST`: (Optional) The hostname of your MySQL server.
- `MYSQL_USER`: (Optional) The username for your MySQL database.
- `MYSQL_PASSWORD`: (Optional) The password for your MySQL database.
- `MYSQL_DB`: (Optional) The name of your MySQL database.

If the MySQL environment variables are not set, the application will use a local SQLite database (`app.db`).
