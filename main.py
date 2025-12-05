import os
import time
import glob
from dotenv import load_dotenv
from google import genai
from google.genai import types


def get_or_create_store(client, display_name):
    """
    Gets an existing File Search Store by display name or creates a new one.
    """
    print(f"Checking for existing store: {display_name}")
    for store in client.file_search_stores.list():
        if store.display_name == display_name:
            print(f"Found existing store: {store.name}")
            return store
    
    print(f"Creating new File Search Store: {display_name}")
    return client.file_search_stores.create(
        config={'display_name': display_name}
    )

def list_stores(client):
    """
    Lists all available File Search Stores and returns them.
    """
    print("\n--- Available File Search Stores ---")
    stores = list(client.file_search_stores.list())
    if not stores:
        print("No stores found.")
        return []

    for i, store in enumerate(stores):
        print(f"{i + 1}. Display Name: {store.display_name}")
        print(f"   Name: {store.name}")
        print("-" * 30)
    # print("------------------------------------\n")
    return stores

def manage_stores(client):
    """
    Allows the user to list files in a store, delete files, or delete the store.
    """
    while True:
        stores = list_stores(client)
        if not stores:
            return

        print("Select a store to manage (enter number) or 'q' to go back:")
        choice = input("> ")
        if choice.lower() == 'q':
            return

        try:
            index = int(choice) - 1
            if 0 <= index < len(stores):
                store = stores[index]
                print(f"\nManaging Store: {store.display_name} ({store.name})")
                
                while True:
                    print("\nOptions:")
                    print("1. List files")
                    print("2. Delete a file")
                    print("3. Delete this store")
                    print("4. Back to store list")
                    
                    sub_choice = input("> ")
                    
                    if sub_choice == '1':
                        print("\nFiles in store:")
                        docs = list(client.file_search_stores.documents.list(parent=store.name))
                        if not docs:
                            print("No files found.")
                        for doc in docs:
                            print(f"- {doc.display_name} ({doc.name})")
                            
                    elif sub_choice == '2':
                        docs = list(client.file_search_stores.documents.list(parent=store.name))
                        if not docs:
                            print("No files to delete.")
                            continue
                            
                        for i, doc in enumerate(docs):
                            print(f"{i + 1}. {doc.display_name}")
                        
                        print("Enter number of file to delete (or 'c' to cancel):")
                        file_choice = input("> ")
                        if file_choice.lower() == 'c':
                            continue
                            
                        try:
                            file_index = int(file_choice) - 1
                            if 0 <= file_index < len(docs):
                                doc_to_delete = docs[file_index]
                                print(f"Deleting {doc_to_delete.display_name}...")
                                client.file_search_stores.documents.delete(name=doc_to_delete.name, config={"force": True})
                                print("Deleted.")
                            else:
                                print("Invalid selection.")
                        except ValueError:
                            print("Invalid input.")

                    elif sub_choice == '3':
                        confirm = input(f"Are you sure you want to DELETE store '{store.display_name}'? (y/n): ")
                        if confirm.lower() == 'y':
                            print(f"Deleting store {store.display_name}...")
                            try:
                                client.file_search_stores.delete(
                                    name=store.name,
                                    config={"force": True}
                                )
                                print("Store deleted.")
                                break # Go back to store list
                            except Exception as e:
                                print(f"Error deleting store: {e}")
                    
                    elif sub_choice == '4':
                        break
                    else:
                        print("Invalid option.")
            else:
                print("Invalid selection.")
        except ValueError:
            print("Invalid input.")

def upload_folder(client, folder_path, store_name_display="My File Store"):
    """
    Uploads files in a folder to a File Search Store, avoiding duplicates.
    """
    file_search_store = get_or_create_store(client, store_name_display)

    # Get existing files in the store
    existing_files = set()
    print("Checking existing files in store...")
    for doc in client.file_search_stores.documents.list(parent=file_search_store.name):
        if doc.custom_metadata:
             for meta in doc.custom_metadata:
                 if meta.key == "original_filename":
                     existing_files.add(meta.string_value)
        # Fallback if we didn't store metadata before, though strictly we should rely on metadata
        # or display_name if unique. Let's use display_name as a proxy if metadata isn't there.
        # However, the previous implementation set display_name to basename.
        # But the API might not return display_name in the list view depending on the SDK version details.
        # Let's assume we can use display_name for now.
        if hasattr(doc, 'display_name') and doc.display_name:
             existing_files.add(doc.display_name)

    files = glob.glob(os.path.join(folder_path, "*"))
    if not files:
        print("No files found in the specified folder.")
        return file_search_store

    print(f"Found {len(files)} files in local folder.")
    
    for file_path in files:
        if os.path.isfile(file_path):
            filename = os.path.basename(file_path)
            if filename in existing_files:
                print(f"Skipping {filename} (already exists)")
                continue

            print(f"Uploading {filename}...")
            # Upload and import the file
            operation = client.file_search_stores.upload_to_file_search_store(
                file=file_path,
                file_search_store_name=file_search_store.name,
                config={
                    'display_name': filename,
                    'custom_metadata': [{'key': 'original_filename', 'string_value': filename}]
                }
            )
            
            # Wait for the operation to complete
            while not operation.done:
                time.sleep(2)
                operation = client.operations.get(operation)
            
            print(f"Uploaded {filename}")

    return file_search_store

def query_store(client, store_name, query):
    """
    Queries the File Search Store.
    """
    print(f"\nQuerying store {store_name} with: '{query}'")
    
    response = client.models.generate_content(
        # model="gemini-3-pro-preview",
        model="gemini-2.5-flash",
        contents=query,
        config=types.GenerateContentConfig(
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_name]
                    )
                )
            ]
        )
    )
    
    print("\nResponse:")
    print(response.text)
    
    # if response.candidates[0].grounding_metadata:
    #      print("\nCitations:")
    #      print(response.candidates[0].grounding_metadata)

def main():
    load_dotenv()
    
    try:
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    except Exception as e:
        print(f"Error initializing client: {e}")
        print("Please ensure GOOGLE_API_KEY or GEMINI_API_KEY environment variable is set.")
        return

    folder_path = "data"
    
    while True:
        print("\n=== Google File Search CLI ===")
        print("1. Upload folder and Query")
        print("2. Manage Stores (List/Delete)")
        print("3. Exit")
        
        choice = input("Select an option: ")
        
        if choice == '1':
            # List folders in stores directory
            stores_folder = "stores"
            if not os.path.exists(stores_folder):
                print(f"Folder '{stores_folder}' does not exist.")
                continue
            
            subfolders = [f.path for f in os.scandir(stores_folder) if f.is_dir()]
            if not subfolders:
                print(f"No folders found in '{stores_folder}'.")
                continue
            
            print("\n--- Available Folders ---")
            for i, folder in enumerate(subfolders):
                print(f"{i + 1}. {os.path.basename(folder)}")
            print("-------------------------")
            
            folder_choice = input("Select a folder to upload (enter number) or 'c' to cancel: ")
            if folder_choice.lower() == 'c':
                continue
            
            try:
                folder_index = int(folder_choice) - 1
                if 0 <= folder_index < len(subfolders):
                    selected_folder = subfolders[folder_index]
                    store_name = os.path.basename(selected_folder)
                    
                    # List existing stores
                    list_stores(client)
                    
                    # Upload files
                    store = upload_folder(client, selected_folder, store_name)
                    
                    if store:
                        # Interactive query loop
                        while True:
                            query = input("\nEnter your question about the files (or 'quit' to exit): ")
                            if query.lower() in ('quit', 'exit'):
                                break
                            
                            try:
                                query_store(client, store.name, query)
                            except Exception as e:
                                print(f"Error during query: {e}")
                else:
                    print("Invalid selection.")
            except ValueError:
                print("Invalid input.")
        
        elif choice == '2':
            manage_stores(client)
            
        elif choice == '3':
            print("Exiting...")
            break
        else:
            print("Invalid option.")

if __name__ == "__main__":
    main()
