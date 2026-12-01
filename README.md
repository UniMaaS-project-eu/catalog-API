# Access API for the Federated Catalog

This folder implements the access API for the Federated Catalog, as defined by the [openapi def](../docs/openapi.json).

## Run the api natively

Install a conda distribution:
```sh
# install
curl -O https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
chmod +x Miniconda3-latest-Linux-x86_64.sh
./Miniconda3-latest-Linux-x86_64.sh

# check (in a new terminal)
conda list
```

Install the required libraries for running this API. In a conda environment the installation can be done through the following:

```sh
conda install -c conda-forge fastapi
conda install conda-forge::pydantic
pip install fastapi[all] python-dotenv uvicorn
```

To run the api mockup, execute:
```sh
start-api.sh
```

The api will run on the port **8001** by default.

## Run the api on docker

See the [Dockerfile](./Dockerfile)

See the [api.env](./api.env)

Do the following:
```sh
# build the image
scripts/build-image.sh

# run the image
docker compose up
```

Open the url `http://localhost/docs` in a browser.

## API Specification and Documentation

This serves as the mid layer for accesing a catalog in UniMaaS. 
The API allows to fetch the datasets provided by a catalog and for a user to send a schema which requests which metadata values should be returned.

The full API documentation, requests and expected responses can be verified through the swagger in **http://localhost:8001/docs**


## Useful documentation

- Uvicorn
  - [Home](https://uvicorn.dev/)


