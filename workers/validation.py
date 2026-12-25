from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Earthquake(BaseModel):

    model_config = ConfigDict(extra="ignore")

    source: str = Field(min_length=1)
    source_event_id: str = Field(min_length=1)
    event_time: str = Field(min_length=1)

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    depth_km: float = Field(ge=-10, le=800)

    magnitude: float = Field(ge=-3, le=10)
    magnitude_type: str | None = None
    magnitude_category: str | None = None
    place: str | None = None


def validate_earthquakes(earthquakes):
    """
    Validate earthquake records and skip invalid records.
    """

    validated_earthquakes = []

    for earthquake in earthquakes:

        try:
            valid_earthquake = Earthquake.model_validate(earthquake)

            validated_earthquakes.append(valid_earthquake.model_dump())

        except ValidationError as error:
            print("Rejected earthquake:", error)

    print(f"Valid earthquakes: {len(validated_earthquakes)}")
    print(f"Rejected earthquakes: {len(earthquakes) - len(validated_earthquakes)}")

    return validated_earthquakes