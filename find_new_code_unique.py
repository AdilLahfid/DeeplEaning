import pandas as pd

# Load the Excel file
file_path = 'code_unique2.xlsx'  # Replace with your file path
data = pd.read_excel(file_path, dtype={'ID': str})  # Ensure 'ID' is treated as string

# Find duplicated and unique IDs
duplicated_ids = data['ID'][data['ID'].duplicated(keep=False)]  # All duplicated IDs
unique_ids = data['ID'][~data['ID'].duplicated(keep=False)]    # All unique IDs

# Save duplicated IDs to a text file
with open('duplicated_ids.txt', 'w') as dup_file:
    dup_file.write('\n'.join(map(str, duplicated_ids.values)))

# Save unique IDs to a text file
with open('unique_ids.txt', 'w') as uniq_file:
    uniq_file.write('\n'.join(map(str, unique_ids.values)))

# Print statistics
print(f"Total IDs: {len(data['ID'])}")
print(f"Duplicated IDs count: {len(duplicated_ids.unique())}")
print(f"Unique IDs count: {len(unique_ids)}")
print("Duplicated IDs saved to 'duplicated_ids.txt'")
print("Unique IDs saved to 'unique_ids.txt'")




# import pandas as pd
#
# # Load the CSV file
# file_path = 'clients_17.csv'  # Replace with your file path
# data = pd.read_csv(file_path, sep='|', dtype={'cli_code': str})  # Ensure 'cli_code' is treated as string
#
# # Find duplicated and unique IDs
# duplicated_ids = data['cli_code'][data['cli_code'].duplicated(keep=False)]  # All duplicated IDs
# unique_ids = data['cli_code'][~data['cli_code'].duplicated(keep=False)]    # All unique IDs
#
# # Save duplicated IDs to a text file
# with open('duplicated_ids.txt', 'w') as dup_file:
#     dup_file.write('\n'.join(map(str, duplicated_ids.values)))
#
# # Save unique IDs to a text file
# with open('unique_ids.txt', 'w') as uniq_file:
#     uniq_file.write('\n'.join(map(str, unique_ids.values)))
#
# # Print statistics
# print(f"Total IDs: {len(data['cli_code'])}")
# print(f"Duplicated IDs count: {len(duplicated_ids.unique())}")
# print(f"Unique IDs count: {len(unique_ids)}")
# print("Duplicated IDs saved to 'duplicated_ids.txt'")
# print("Unique IDs saved to 'unique_ids.txt'")