import psycopg2
from datetime import datetime

# Database connection parameters
DB_PARAMS = {
    'dbname': 'TempOfficielPharma',
    'user': 'postgres',
    'password': 'postgres',
    'host': 'localhost',
    'port': 5432
}

def generate_inserts():
    conn = None  # Initialize the connection variable
    try:
        # Connect to the PostgreSQL database
        conn = psycopg2.connect(**DB_PARAMS)
        cursor = conn.cursor()

        # Fetch the IDs of pharmacies
        cursor.execute("SELECT id FROM pharmacie;")
        pharmacies = cursor.fetchall()

        # Define the schedule templates
        schedules = [
            (1, "08:00-12:00,13:00-19:00", False),
            (2, "08:00-12:00,13:00-19:00", False),
            (3, "08:00-12:00,13:00-19:00", False),
            (4, "08:00-12:00,13:00-19:00", False),
            (5, "08:00-12:00,13:00-19:00", False),
            (6, "08:00-12:00", False),
            (7, "08:00-12:00,13:00-19:00", True)
        ]

        # Current timestamp for creation and modification dates
        datecreation = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # Prepare the SQL insert statements
        inserts = []
        for pharmacy in pharmacies:
            pharmacy_id = pharmacy[0]
            for schedule in schedules:
                joursemaine, creneaux, ferme = schedule
                datemodification = datecreation if ferme else 'NULL'
                inserts.append(
                    f"INSERT INTO horaire_pharmacie (joursemaine, creneaux, date_exceptionnelle, ferme, datecreation, datemodification, pharmacie_id) "
                    f"VALUES ({joursemaine}, '{creneaux}', NULL, {str(ferme).upper()}, '{datecreation}', {f'\'{datemodification}\'' if ferme else 'NULL'}, {pharmacy_id});"
                )

        # Write the generated inserts to a file
        with open('insert_horaire_pharmacies.sql', 'w', encoding='utf-8') as file:
            file.write('\n'.join(inserts))

        print("SQL inserts have been written to 'insert_horaire_pharmacies.sql'")

    except psycopg2.Error as e:
        print("Database error:", e)
    except Exception as e:
        print("Error:", e)
    finally:
        # Close the database connection
        if conn:
            conn.close()

if __name__ == "__main__":
    generate_inserts()
