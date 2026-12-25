"""Create a parent account for a local, synthetic lab."""
import argparse
import getpass
import os
import uuid
from .models import Database, run
from .security import password_hash

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("username")
    args=parser.parse_args()
    pw=getpass.getpass("Password (min 10 chars): ")
    db=Database(os.environ.get("OGK_DB","openguard.sqlite"))
    with db.transaction() as conn:
        run(conn,"INSERT INTO parents(id,username,password) VALUES(?,?,?)",(str(uuid.uuid4()),args.username.lower(),password_hash(pw)))
    print("Parent account created.")

if __name__=="__main__": main()
