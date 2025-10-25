import os
import requests
import random
import datetime
from flask import Flask, jsonify, request, abort, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import Index, func
from PIL import Image, ImageDraw, ImageFont

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, '.env'))
app = Flask(__name__)

# --- Database Configuration (with MySQL fallback) ---

# Try to load MySQL config from environment variables
mysql_host = os.environ.get('MYSQL_HOST')
mysql_user = os.environ.get('MYSQL_USER')
mysql_pass = os.environ.get('MYSQL_PASSWORD')
mysql_db = os.environ.get('MYSQL_DB')

if all([mysql_host, mysql_user, mysql_pass, mysql_db]):
    # Use MySQL: Construct the connection string
    app.config['SQLALCHEMY_DATABASE_URI'] = \
        f'mysql+mysqlconnector://{mysql_user}:{mysql_pass}@{mysql_host}/{mysql_db}?'
    print("INFO: Using MySQL database (with mysql-connector).")
else:
    # Fall back to SQLite
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app.db')
    app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{db_path}'
    print("INFO: MySQL config not set. Falling back to SQLite.")

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

COUNTRIES_API_URL = "https://restcountries.com/v2/all?fields=name,capital,region,population,flag,currencies"
RATES_API_URL = "https://open.er-api.com/v6/latest/USD"

CACHE_DIR = os.path.join(app.root_path, 'cache')
SUMMARY_IMAGE_PATH = os.path.join(CACHE_DIR, 'summary.png')
LAST_REFRESH_PATH = os.path.join(CACHE_DIR, 'last_refresh.txt')

class Country(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    capital = db.Column(db.String(100), nullable=True)
    region = db.Column(db.String(100), nullable=True)
    population = db.Column(db.Integer, nullable=False)
    currency_code = db.Column(db.String(10), nullable=True)
    exchange_rate = db.Column(db.Float, nullable=True)
    estimated_gdp = db.Column(db.Float, nullable=True)
    flag_url = db.Column(db.String(255), nullable=True)
    last_refreshed_at = db.Column(db.DateTime, nullable=False, default=datetime.datetime.utcnow)

    # This creates a case-insensitive unique index on the 'name' column
    __table_args__ = (
        Index('ix_country_name_case_insensitive', func.lower(name), unique=True),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "capital": self.capital,
            "region": self.region,
            "population": self.population,
            "currency_code": self.currency_code,
            "exchange_rate": self.exchange_rate,
            "estimated_gdp": self.estimated_gdp,
            "flag_url": self.flag_url,
            "last_refreshed_at": self.last_refreshed_at.isoformat() + 'Z'
        }


def get_last_refresh_time():
    """Reads the last refresh timestamp from the cache file."""
    try:
        with open(LAST_REFRESH_PATH, 'r') as f:
            return f.read().strip()
    except FileNotFoundError:
        return None

def set_last_refresh_time(dt_object):
    """Writes the current refresh timestamp to the cache file."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    timestamp_str = dt_object.isoformat() + 'Z'
    with open(LAST_REFRESH_PATH, 'w') as f:
        f.write(timestamp_str)

def calculate_estimated_gdp(population, exchange_rate):
    """
    Calculates the estimated GDP based on population and exchange rate.
    Returns None if calculation is not possible.
    """
    if not all([population, exchange_rate, exchange_rate > 0]):
        return None
    
    multiplier = random.uniform(1000, 2000)
    return (population * multiplier) / exchange_rate

def generate_summary_image():
    """
    Generates and saves a summary image with stats.
    """
    os.makedirs(CACHE_DIR, exist_ok=True)

    try:
        # Get data
        total_countries = Country.query.count()
        top_5_gdp = Country.query.filter(Country.estimated_gdp.isnot(None)) \
                                 .order_by(db.desc(Country.estimated_gdp)) \
                                 .limit(5).all()
        last_refresh = get_last_refresh_time() or "N/A"

        # Create image
        img_width = 400
        img_height = 200 + (len(top_5_gdp) * 20)
        img = Image.new('RGB', (img_width, img_height), color='white')
        d = ImageDraw.Draw(img)

        # Load font
        try:
            # Try to load a common font
            font = ImageFont.truetype("arial.ttf", 15)
            small_font = ImageFont.truetype("arial.ttf", 12)
        except IOError:
            # Fallback to default font
            font = ImageFont.load_default()
            small_font = ImageFont.load_default()

        # Draw text
        d.text((10, 10), "Country Data Summary", fill='black', font=font)
        d.text((10, 35), f"Total Countries: {total_countries}", fill='black', font=font)
        d.text((10, 60), f"Last Refresh: {last_refresh}", fill='black', font=font)
        
        d.text((10, 90), "Top 5 by Estimated GDP:", fill='black', font=font)
        
        y_pos = 115
        for i, country in enumerate(top_5_gdp):
            gdp_str = f"${country.estimated_gdp:,.0f}"
            text = f"{i+1}. {country.name} ({gdp_str})"
            d.text((20, y_pos), text, fill='black', font=small_font)
            y_pos += 20

        # Save image
        img.save(SUMMARY_IMAGE_PATH, 'PNG')
        app.logger.info(f"Summary image generated at {SUMMARY_IMAGE_PATH}")

    except Exception as e:
        app.logger.error(f"Failed to generate summary image: {e}")


# --- API Endpoints ---

@app.route('/countries/refresh', methods=['POST'])
def refresh_countries():
    """
    Fetches data from external APIs, processes it, and updates the database.
    """
    try:
        # 1. Fetch Country Data
        countries_response = requests.get(COUNTRIES_API_URL, timeout=10)
        countries_response.raise_for_status()
        countries_data = countries_response.json()
    except requests.RequestException as e:
        app.logger.error(f"Failed to fetch from restcountries: {e}")
        return jsonify({
            "error": "External data source unavailable", 
            "details": "Could not fetch data from restcountries.com"
        }), 503

    try:
        # 2. Fetch Exchange Rates
        rates_response = requests.get(RATES_API_URL, timeout=10)
        rates_response.raise_for_status()
        rates_data = rates_response.json().get('rates', {})
    except requests.RequestException as e:
        app.logger.error(f"Failed to fetch from open.er-api: {e}")
        return jsonify({
            "error": "External data source unavailable", 
            "details": "Could not fetch data from open.er-api.com"
        }), 503

    try:
        # 3. Process and Store Data
        current_time = datetime.datetime.utcnow()
        processed_count = 0
        
        # --- NEW ROBUST FIX ---
        # 1. Fetch all existing countries from the DB *once*.
        # We map lowercase_name -> CountryObject for fast lookup.
        existing_countries_db = {
            country.name.lower(): country 
            for country in Country.query.all()
        }

        # 2. Set to track names processed IN THIS BATCH (handles API duplicates)
        processed_names_in_batch = set()
        # --- END NEW FIX ---
        
        for country_data in countries_data:
            name = country_data.get('name')
            population = country_data.get('population')

            if not name or population is None:
                continue

            name_lower = name.lower()
            if name_lower in processed_names_in_batch:
                # Skip API duplicate
                continue
            processed_names_in_batch.add(name_lower)

            # Handle currency
            currency_code = None
            currencies_list = country_data.get('currencies')
            if currencies_list and len(currencies_list) > 0:
                currency_code = currencies_list[0].get('code')

            # Handle exchange rate and GDP
            exchange_rate = None
            estimated_gdp = 0

            if currency_code:
                exchange_rate = rates_data.get(currency_code)
                if exchange_rate:
                    estimated_gdp = calculate_estimated_gdp(population, exchange_rate)
                else:
                    estimated_gdp = None

            # 4. Update vs. Insert Logic (using our pre-fetched dictionary)
            existing_country = existing_countries_db.get(name_lower)

            if existing_country:
                # Update existing record
                existing_country.capital = country_data.get('capital')
                existing_country.region = country_data.get('region')
                existing_country.population = population
                existing_country.flag_url = country_data.get('flag')
                existing_country.currency_code = currency_code
                existing_country.exchange_rate = exchange_rate
                existing_country.estimated_gdp = estimated_gdp
                existing_country.last_refreshed_at = current_time
            else:
                # Insert new record
                new_country = Country(
                    name=name, # Store the original-cased name
                    capital=country_data.get('capital'),
                    region=country_data.get('region'),
                    population=population,
                    flag_url=country_data.get('flag'),
                    currency_code=currency_code,
                    exchange_rate=exchange_rate,
                    estimated_gdp=estimated_gdp,
                    last_refreshed_at=current_time
                )
                db.session.add(new_country)
            
            processed_count += 1

        # Commit all changes at the end
        db.session.commit()
        
        # 5. Update cache files
        set_last_refresh_time(current_time)
        generate_summary_image()

        return jsonify({
            "status": "success", 
            "countries_processed": processed_count,
            "last_refreshed_at": current_time.isoformat() + 'Z'
        }), 200

    except SQLAlchemyError as e:
        db.session.rollback()
        app.logger.error(f"Database error during refresh: {e}")
        if "UNIQUE constraint failed" in str(e):
            return jsonify({
                "error": "Internal server error", 
                "details": "Database unique constraint violation. This may be due to data sync issues."
            }), 500
        return jsonify({"error": "Internal server error", "details": "Database operation failed"}), 500
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Unhandled error during refresh: {e}")
        return jsonify({"error": "Internal server error", "details": str(e)}), 500

@app.route('/countries', methods=['GET'])
def get_countries():
    """
    Gets all countries from the DB, with optional filtering and sorting.
    """
    try:
        query = Country.query

        # Filtering
        region = request.args.get('region')
        if region:
            query = query.filter(Country.region == region)

        currency = request.args.get('currency')
        if currency:
            query = query.filter(Country.currency_code == currency)

        # Sorting
        sort = request.args.get('sort')
        if sort == 'gdp_desc':
            query = query.order_by(db.desc(Country.estimated_gdp))
        # Add other sorting if needed, e.g., 'gdp_asc'
        elif sort == 'gdp_asc':
             query = query.order_by(Country.estimated_gdp)

        countries = query.all()
        return jsonify([country.to_dict() for country in countries])
    
    except Exception as e:
        app.logger.error(f"Error in /countries: {e}")
        return jsonify({"error": "Internal server error"}), 500


@app.route('/countries/<string:name>', methods=['GET'])
def get_country_by_name(name):
    """
    Gets a single country by its name (case-insensitive).
    """
    try:
        country = Country.query.filter(
            db.func.lower(Country.name) == name.lower()
        ).first()
        
        if not country:
            return jsonify({"error": "Country not found"}), 404
            
        return jsonify(country.to_dict())

    except Exception as e:
        app.logger.error(f"Error in /countries/<name>: {e}")
        return jsonify({"error": "Internal server error"}), 500


@app.route('/countries/<string:name>', methods=['DELETE'])
def delete_country_by_name(name):
    """
    Deletes a single country by its name (case-insensitive).
    """
    try:
        country = Country.query.filter(
            db.func.lower(Country.name) == name.lower()
        ).first()

        if not country:
            return jsonify({"error": "Country not found"}), 404

        db.session.delete(country)
        db.session.commit()
        
        return jsonify({"message": f"Country '{country.name}' deleted successfully"}), 200

    except SQLAlchemyError as e:
        db.session.rollback()
        app.logger.error(f"Database error during delete: {e}")
        return jsonify({"error": "Internal server error", "details": "Database operation failed"}), 500
    except Exception as e:
        app.logger.error(f"Error in DELETE /countries/<name>: {e}")
        return jsonify({"error": "Internal server error"}), 500


@app.route('/status', methods=['GET'])
def get_status():
    """
    Returns the total number of countries and the last refresh time.
    """
    try:
        total_countries = Country.query.count()
        last_refresh = get_last_refresh_time()
        
        return jsonify({
            "total_countries": total_countries,
            "last_refreshed_at": last_refresh
        })
    except Exception as e:
        app.logger.error(f"Error in /status: {e}")
        return jsonify({"error": "Internal server error"}), 500


@app.route('/countries/image', methods=['GET'])
def get_summary_image():
    """
    Serves the generated summary.png image.
    """
    if not os.path.exists(SUMMARY_IMAGE_PATH):
        return jsonify({"error": "Summary image not found"}), 404
        
    return send_from_directory(CACHE_DIR, 'summary.png')


# --- Generic Error Handlers ---

@app.errorhandler(404)
def not_found_error(error):
    # This handles general 404s (e.g., /bad-route)
    # Specific "Country not found" 404s are handled in the endpoints.
    return jsonify({"error": "Not Found"}), 404

@app.errorhandler(400)
def bad_request_error(error):
    # The prompt's validation example is more for a POST/PUT with a body.
    # We return a generic 400 here.
    return jsonify({"error": "Bad Request"}), 400

@app.errorhandler(500)
def internal_error(error):
    return jsonify({"error": "Internal server error"}), 500


# --- CLI Command for DB Initialization ---

@app.cli.command('init-db')
def init_db_command():
    """Creates the database tables and cache directory."""
    with app.app_context():
        db.create_all()
    os.makedirs(CACHE_DIR, exist_ok=True)
    print('Initialized the database and cache directory.')


# --- Main Runner ---

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=True, host='0.0.0.0', port=port)