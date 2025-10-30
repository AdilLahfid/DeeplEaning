import pandas as pd
from collections import defaultdict, Counter
from datetime import datetime


def analyze_sectors(df):
    """
    Analyze sectors data to understand unique values and duplicates.
    """
    # Get all non-null sector values
    all_sectors = df[pd.notna(df['quartier'])]['quartier'].str.strip()

    # Count occurrences of each sector
    sector_counts = Counter(all_sectors)

    print("\n=== Sector Analysis ===")
    print(f"Total sector occurrences: {len(all_sectors)}")
    print(f"Unique sector names: {len(sector_counts)}")

    print("\n=== Top 10 Most Common Sectors ===")
    for sector, count in sector_counts.most_common(10):
        print(f"'{sector}': {count} occurrences")

    return sector_counts


def process_excel_data(file_path):
    """
    Process the Excel file containing pharmacy data and extract all cities and sectors.
    """
    try:
        # Read the Excel file
        df = pd.read_excel(file_path)

        print("\n=== Initial Data Statistics ===")
        print(f"Total rows in Excel: {len(df)}")
        print(f"Unique cities in VILLE column: {df['VILLE'].nunique()}")
        print(f"Unique sectors in quartier column: {df['quartier'].nunique()}")

        # Analyze sectors in detail
        sector_counts = analyze_sectors(df)

        # Get unique cities and sectors
        all_cities = set(df[pd.notna(df['VILLE'])]['VILLE'].str.strip())
        all_sectors = set(df[pd.notna(df['quartier'])]['quartier'].str.strip())

        # Get the first city association for each sector (if any)
        sector_city_map = {}
        for _, row in df.iterrows():
            if pd.notna(row['quartier']) and pd.notna(row['VILLE']):
                sector = row['quartier'].strip()
                city = row['VILLE'].strip()
                if sector not in sector_city_map:  # Only take the first city association
                    sector_city_map[sector] = city

        print("\n=== Final Statistics ===")
        print(f"Total unique cities: {len(all_cities)}")
        print(f"Total unique sectors: {len(all_sectors)}")

        return {
            'all_cities': sorted(list(all_cities)),
            'all_sectors': sorted(list(all_sectors)),
            'sector_city_map': sector_city_map
        }

    except Exception as e:
        print(f"Error processing the Excel file: {str(e)}")
        raise


def generate_sql_queries(data):
    """
    Generate SQL INSERT queries for cities and sectors.
    """
    if not data:
        return None, None

    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cities_sql = []
    sectors_sql = []

    # Generate city inserts
    city_id_map = {}
    for i, city in enumerate(data['all_cities'], start=1):
        city_id_map[city] = i
        city_sql = f"""INSERT INTO public.ville (id, libelle, datecreation, datemodification)
SELECT {i}, '{city}', '{current_time}', '{current_time}'
WHERE NOT EXISTS (SELECT 1 FROM public.villes WHERE libelle = '{city}');"""
        cities_sql.append(city_sql)

    # Generate sector inserts - one per unique sector
    for sector in data['all_sectors']:
        # Get the associated city (if any)
        city = data['sector_city_map'].get(sector)
        city_id = city_id_map[city] if city else 'NULL'

        sector_sql = f"""INSERT INTO public.secteur (libelle, ville_id, datecreation, datemodification)
SELECT '{sector}', {city_id}, '{current_time}', '{current_time}'
WHERE NOT EXISTS (SELECT 1 FROM public.secteurs WHERE libelle = '{sector}');"""
        sectors_sql.append(sector_sql)

    return cities_sql, sectors_sql


def save_sql_queries(cities_sql, sectors_sql, output_file="insert_queries.sql"):
    """
    Save the SQL queries to a file.
    """
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("-- Start Transaction\n")
        f.write("BEGIN;\n\n")

        f.write("-- Cities INSERT statements\n")
        f.write("\n".join(cities_sql))
        f.write("\n\n-- Sectors INSERT statements\n")
        f.write("\n".join(sectors_sql))

        f.write("\n\nCOMMIT;\n")

    print(f"\nSQL queries have been saved to '{output_file}'")


# Usage
if __name__ == "__main__":
    file_path = "pharmacies.xlsx"

    try:
        data = process_excel_data(file_path)

        if data:
            # Generate and save SQL queries
            cities_sql, sectors_sql = generate_sql_queries(data)
            save_sql_queries(cities_sql, sectors_sql)

            print("\n=== Final Counts ===")
            print(f"Number of cities to insert: {len(cities_sql)}")
            print(f"Number of sectors to insert: {len(sectors_sql)}")
    except Exception as e:
        print(f"Script failed with error: {str(e)}")