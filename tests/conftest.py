"""Select the isolated PostgreSQL database before importing application modules."""

import os

os.environ["TF_TEST"] = "1"
