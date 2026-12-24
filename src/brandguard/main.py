from dotenv import load_dotenv

load_dotenv()

from brandguard.cli.commands import app

if __name__ == "__main__":
    app()
