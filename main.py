"""Deploys the OpenAPI implementation for the federated catalog of UniMaaS"""

import os
from typing import Any, cast
import json

import requests
from fastapi import FastAPI, HTTPException
from dotenv import load_dotenv
from pydantic import ConfigDict, BaseModel

# Load .env file
DOTENV_FILE = "api.env"
load_dotenv(DOTENV_FILE)

FC_ENDPOINT = os.getenv("DMS_FC_ADDRESS")
PARTICIPANT = os.getenv("PARTICIPANT")

app = FastAPI(
    title="Access API for the federated catalog of UniMaaS",
    description="Access API for the federated catalog of UniMaaS.",
    version="1.0.0",
    swagger_ui_parameters={"defaultModelsExpandDepth": 1},
)


@app.get("/")
def read_root():
    """Function to indicate the API is running"""
    return {"message": "Federated Catalog API running"}


def _load_example_filtered_dataset() -> dict[str, Any]:
    """Loads the filters from the given filter JSON file.
    Default to a fallback if not configured."""
    filter_example_file = os.getenv("EXAMPLE_FILTERS")
    if not filter_example_file:
        return {"metadata_tag": "value1"}
    with open(filter_example_file, "r", encoding="utf-8") as filter_f:
        return json.load(filter_f)


class MetadataCriterion(BaseModel):
    """Metadata that the users wants to have returned from the dataset."""

    properties: str
    value: str | None = None


class SearchRequest(BaseModel):
    """Search request models that the users sends to the API."""

    metadatacriteria: list[MetadataCriterion] | None = None
    participant: str | None = None
    recursion: bool | None = None

    model_config = ConfigDict(
        json_schema_extra={"examples": [_load_example_filtered_dataset()]}
    )


def _filter_response_non_recursive(
    part: dict[str, Any], metadatacritera: list[MetadataCriterion]
) -> tuple[dict[str, Any], bool]:
    """Only filters the given dataset on the top-most-level."""
    result: dict[str, Any] = {}
    dataset_should_return = True
    for key in part:
        for filt in metadatacritera:
            if key == filt.properties:
                if filt.value is None or filt.value == part[key]:
                    result[key] = part[key]
                else:
                    dataset_should_return = False
    return result, dataset_should_return


def _check_filter_value_for_part(
    part: dict[str, Any] | list[Any], filter_value: MetadataCriterion
) -> tuple[dict[str, Any], bool]:
    """Filters one part of the filters through the dataset recursively."""
    result: dict[str, Any] = {}
    dataset_should_return = True
    if isinstance(part, dict):
        if filter_value.properties in part:
            if (
                filter_value.value is None
                or filter_value.value == part[filter_value.properties]
            ):
                result[filter_value.properties] = part[filter_value.properties]
            else:
                dataset_should_return = False
        else:
            for key in part:
                recur_result, recur_dataset_should_return = (
                    _check_filter_value_for_part(part[key], filter_value)
                )
                result |= recur_result
                dataset_should_return &= recur_dataset_should_return
    else:
        if not isinstance(part, str):
            for item in part:
                if isinstance(item, dict):
                    cast_item = cast(dict[str, Any], item)
                elif isinstance(item, list):
                    cast_item = cast(list[Any], item)
                else:
                    return result, dataset_should_return
                recur_result, recur_dataset_should_return = (
                    _check_filter_value_for_part(cast_item, filter_value)
                )
                result |= recur_result
                dataset_should_return &= recur_dataset_should_return

    return result, dataset_should_return


def _check_for_participant_id(
    part: dict[str, Any], recursive: bool, participant_id: str | None
) -> tuple[dict[str, Any], bool]:
    """Checks if a participant id is given and if so if it matches."""

    if PARTICIPANT is None:
        raise HTTPException(
            status_code=500, detail="Participant tag is not configured."
        )

    if not recursive:
        if PARTICIPANT in part:
            if participant_id is None:
                return {PARTICIPANT: part[PARTICIPANT]}, True
            if part[PARTICIPANT] == participant_id:
                return {PARTICIPANT: part[PARTICIPANT]}, True
            return {}, False
        if participant_id is None:
            return {}, True
        return {}, False

    # Recursive part
    if PARTICIPANT in part:
        result, return_bool = _check_for_participant_id(part, False, participant_id)
    else:
        result: dict[str, Any] = {}
        return_bool: bool = True
        for key, value in part.items():
            if isinstance(value, dict) or isinstance(value, list):
                new_result, new_return_bool = _check_for_participant_id(
                    part[key], recursive, participant_id
                )
                result |= new_result
                new_return_bool &= return_bool

    return result, return_bool


def _filter_response_recursive(
    part: dict[str, Any], metadatacriteria: list[MetadataCriterion]
) -> tuple[dict[str, Any], bool]:
    """Filters the given dataset on all levels recursively.

    Args:
        part (dict[str, Any]): One dataset given by the catalog.
        metadatacriteria (list[MetadataCriterion]): List of metadata criteria,
            provided by the user.

    Returns:
        dict[str, Any]: Result to be given back for this dataset by the API.
    """
    ds_return = True
    result: dict[str, Any] = {}
    for filter_part in metadatacriteria:
        recur_result, recur_ds_return = _check_filter_value_for_part(part, filter_part)
        if filter_part.value is not None:
            if filter_part.properties not in recur_result:
                recur_ds_return = False
        ds_return &= recur_ds_return
        result |= recur_result
    return result, ds_return


def _filter_response(
    filters: SearchRequest, data_part: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Filters the response with the given filters."""
    results: list[dict[str, Any]] = []
    for part in data_part:
        final_result: dict[str, Any] = {}
        final_ds_return = True
        if not filters.recursion:
            if filters.metadatacriteria:
                result, ds_return = _filter_response_non_recursive(
                    part, filters.metadatacriteria
                )
                final_result |= result
                final_ds_return &= ds_return

            participant_result, participant_ds_return = _check_for_participant_id(
                part, False, filters.participant
            )
            final_result |= participant_result
            final_ds_return &= participant_ds_return
        else:
            if filters.metadatacriteria:
                result, ds_return = _filter_response_recursive(
                    part, filters.metadatacriteria
                )
                final_result |= result
                final_ds_return &= ds_return

            participant_result, participant_ds_return = _check_for_participant_id(
                part, True, filters.participant
            )
            final_result |= participant_result
            final_ds_return &= participant_ds_return

        if final_ds_return:
            results.append(final_result)
    return results


@app.post(
    "/datasets",
    responses={
        200: {
            "content": {
                "application/json": {
                    "example": [
                        {
                            "metadatacriteria": [
                                {
                                    "properties": "metadata_tag",
                                    "value": "metadata_value",
                                }
                            ],
                            "participantId": "participant1",
                            "recursie": 1,
                        }
                    ]
                }
            }
        }
    },
)
def get_datasets_metadata(
    filters: SearchRequest | None = None,
) -> list[dict[str, Any]]:
    """Gets all datasets and filters them if applicable."""
    all_datasets = _retrieve_datasets()

    try:
        if not filters:
            return all_datasets
        return _filter_response(filters, all_datasets)
    except ValueError as e:
        raise HTTPException(
            status_code=502,
            detail=(f"Something went wrong with the filters: {e}"),
        ) from e


def _retrieve_datasets() -> list[dict[str, Any]]:
    """Get all datasets from catalog without"""
    api_key = os.getenv("FEDERATED_CATALOG_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=500, detail="Catalog API key is not configured."
        )
    if not FC_ENDPOINT:
        raise HTTPException(
            status_code=500, detail="Federated catalog endpoint is not configured."
        )

    # Headers and payload for the request to the federated catalog
    headers: dict[str, str] = {
        "Accept": "*/*",
        "Content-Type": "application/json",
        "X-Api-Key": api_key,
    }
    payload: dict[str, list[str] | str] = {
        "@context": ["https://w3id.org/edc/connector/management/v0.0.1"],
        "@type": "QuerySpec",
    }

    # Send the request to the federated catalog to fetch the data to parse
    try:
        response = requests.post(
            FC_ENDPOINT,
            headers=headers,
            json=payload,
            timeout=15,
        )
    except requests.exceptions.RequestException as e:
        raise HTTPException(
            status_code=502, detail=f"Could not reach federated catalog: {e}"
        ) from e

    if not response.ok:
        raise HTTPException(
            status_code=502,
            detail=f"Federated catalog returned {response.status_code}: {response.text[:500]}",
        )

    return response.json()
