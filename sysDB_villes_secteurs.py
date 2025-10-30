import csv
import re
from datetime import datetime


def read_existing_data(villes_csv, secteurs_csv):
    # Read existing cities
    existing_cities = {}
    max_city_id = 0
    with open(villes_csv, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            existing_cities[row['libelle'].lower()] = int(row['id'])
            max_city_id = max(max_city_id, int(row['id']))

    # Read existing sectors
    existing_sectors = set()
    max_sector_id = 0
    with open(secteurs_csv, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            existing_sectors.add((row['libelle'].lower(), int(row['ville_id'])))
            max_sector_id = max(max_sector_id, int(row['id']))

    return existing_cities, existing_sectors, max_city_id, max_sector_id


def process_sql_file(input_file, output_file, existing_cities, existing_sectors, max_city_id, max_sector_id):
    with open(input_file, 'r') as f:
        sql_content = f.read()

    # Split the file into city and sector inserts
    city_inserts = re.findall(r'INSERT INTO public\.villes.*?;', sql_content, re.DOTALL)
    sector_inserts = re.findall(r'INSERT INTO public\.secteurs.*?;', sql_content, re.DOTALL)

    new_city_id = max_city_id + 1
    new_sector_id = max_sector_id + 1

    # Process cities
    new_city_inserts = []
    for insert in city_inserts:
        # Extract city name using regex
        match = re.search(r"libelle = '([^']+)'", insert)
        if match:
            city_name = match.group(1).replace('+', ' ').lower()
            if city_name not in existing_cities:
                # Modify the insert statement to use the new ID
                new_insert = re.sub(r'SELECT \d+,', f'SELECT {new_city_id},', insert)
                new_city_inserts.append(new_insert)
                existing_cities[city_name] = new_city_id
                new_city_id += 1

    # Process sectors
    new_sector_inserts = []
    for insert in sector_inserts:
        # Extract sector name and city_id using regex
        sector_match = re.search(r"libelle = '([^']+)'", insert)
        city_id_match = re.search(r"ville_id, (\d+),", insert)

        if sector_match and city_id_match:
            sector_name = sector_match.group(1).lower()
            city_id = int(city_id_match.group(1))

            if (sector_name, city_id) not in existing_sectors:
                # Add ID to the sector insert
                new_insert = insert.replace(
                    'INSERT INTO public.secteurs (libelle',
                    f'INSERT INTO public.secteurs (id, libelle'
                )
                new_insert = new_insert.replace(
                    f"SELECT '{sector_match.group(1)}'",
                    f"SELECT {new_sector_id}, '{sector_match.group(1)}'"
                )
                new_sector_inserts.append(new_insert)
                new_sector_id += 1

    # Write the new SQL file
    with open(output_file, 'w') as f:
        f.write("-- Generated SQL with filtered inserts\n")
        f.write("BEGIN;\n\n")

        if new_city_inserts:
            f.write("-- Cities INSERT statements\n")
            f.write("\n".join(new_city_inserts))
            f.write("\n\n")

        if new_sector_inserts:
            f.write("-- Sectors INSERT statements\n")
            f.write("\n".join(new_sector_inserts))
            f.write("\n\n")

        f.write("COMMIT;\n")


def main():
    # File paths
    input_sql = 'insert_queries.sql'
    output_sql = 'filtered_inserts.sql'
    villes_csv = 'villes_postgres.csv'
    secteurs_csv = 'secteurs_postgres.csv'

    # Read existing data
    existing_cities, existing_sectors, max_city_id, max_sector_id = read_existing_data(
        villes_csv, secteurs_csv
    )

    # Process the SQL file
    process_sql_file(
        input_sql,
        output_sql,
        existing_cities,
        existing_sectors,
        max_city_id,
        max_sector_id
    )


if __name__ == "__main__":
    main()