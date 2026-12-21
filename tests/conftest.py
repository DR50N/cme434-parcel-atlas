"""Read-only S01 fixtures. No listing websites, credentials or account sessions are used."""
import pytest
from atlas.config import OUT, DEMO, PUBLIC
from atlas.geo import Geography
from atlas.intake import read_table
from atlas.pipeline import reopen
from atlas.server import create_app

@pytest.fixture(scope="session")
def geo():
    return Geography()

@pytest.fixture(scope="session")
def source():
    return read_table((DEMO/"simulated_listings.csv").read_bytes(),"csv",PUBLIC)

@pytest.fixture(scope="session")
def run(geo):
    return reopen(geo,OUT/"simulation")

@pytest.fixture(scope="session")
def app(geo,run):
    return create_app(geo,run)

@pytest.fixture
def client(app):
    return app.test_client()
