import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError

import labware as lw
from labware import AlignmentReference, Labware, OuterDimensions, WellDimensions
from labware.schema import SCHEMA_URL, json_schema

parametrize = pytest.mark.parametrize


def test_valid_outer_dimensions() -> None:
    """Test creating valid outer dimensions."""
    dims = OuterDimensions(
        length=0.12776,  # 127.76mm SBS standard
        width=0.08548,  # 85.48mm SBS standard
        height=0.01435,  # 14.35mm typical plate height
    )

    assert dims.length == 0.12776
    assert dims.width == 0.08548
    assert dims.height == 0.01435


def test_outer_dimensions_required_fields() -> None:
    """Test that all fields are required."""
    with pytest.raises(ValidationError) as exc_info:
        OuterDimensions.model_validate({})

    error_message = str(exc_info.value)
    assert "length" in error_message
    assert "width" in error_message
    assert "height" in error_message


def test_outer_dimensions_negative_values() -> None:
    """Test that negative dimensions are allowed (for validation at higher level)."""
    # Note: Pydantic doesn't validate physical constraints by default
    dims = OuterDimensions(length=-0.1, width=0.08548, height=0.01435)
    assert dims.length == -0.1


def test_valid_well_dimensions_384_well() -> None:
    """Test creating valid 384-well plate dimensions."""
    wells = WellDimensions(
        pitch=0.0045,  # 4.5mm pitch for 384-well
        rows=16,  # A-P
        columns=24,  # 1-24
        shape="circle",
        diameter=0.0032,  # 3.2mm diameter
        depth=0.0105,  # 10.5mm depth
        bottom_shape="flat",
    )

    assert wells.pitch == 0.0045
    assert wells.rows == 16
    assert wells.columns == 24
    assert wells.shape == "circle"
    assert wells.diameter == 0.0032
    assert wells.depth == 0.0105
    assert wells.bottom_shape == "flat"


def test_valid_well_dimensions_96_well() -> None:
    """Test creating valid 96-well plate dimensions."""
    wells = WellDimensions(
        pitch=0.009,  # 9mm pitch for 96-well
        rows=8,  # A-H
        columns=12,  # 1-12
        shape="circle",
        diameter=0.0064,  # 6.4mm diameter
        depth=0.0107,  # 10.7mm depth
        bottom_shape="u",
    )

    assert wells.rows == 8
    assert wells.columns == 12
    assert wells.pitch == 0.009
    assert wells.bottom_shape == "u"


def test_well_dimensions_square_wells() -> None:
    """Test creating square well dimensions."""
    wells = WellDimensions(
        pitch=0.009,
        rows=8,
        columns=12,
        shape="square",
        diameter=0.0064,  # For square wells, this might represent side length
        depth=0.0107,
        bottom_shape="flat",
    )

    assert wells.shape == "square"
    assert wells.bottom_shape == "flat"


def test_well_dimensions_rectangle_wells() -> None:
    wells = WellDimensions(
        pitch=0.12776,
        rows=1,
        columns=1,
        shape="rectangle",
        diameter=0.0798,
        width=0.1221,
        height=0.0798,
        depth=0.0125,
        bottom_shape="flat",
    )

    assert wells.shape == "rectangle"
    assert wells.width == 0.1221
    assert wells.height == 0.0798
    assert wells.diameter == 0.0798
    assert wells.width_top is None
    assert wells.height_top is None


def test_well_dimensions_rectangle_opening() -> None:
    wells = WellDimensions(
        pitch=0.009,
        rows=8,
        columns=12,
        shape="circle",
        top_shape="rectangle",
        diameter=0.003,
        diameter_top=0.006,
        width_top=0.008,
        height_top=0.006,
        depth=0.0107,
        bottom_shape="flat",
    )

    assert wells.width is None
    assert wells.width_top == 0.008
    assert wells.height_top == 0.006


@parametrize(
    'changes,expected_message',
    [
        ({"height": None}, "rectangle wells need both a width and a height"),
        ({"width": None}, "rectangle wells need both a width and a height"),
        ({"shape": "circle"}, "not of circle wells"),
        ({"width_top": 0.124}, "needs both width_top and height_top"),
        (
            {"top_shape": "circle", "width_top": 0.124, "height_top": 0.082},
            "not of a circle one",
        ),
        (
            {"shape": "square", "width": None, "height": None, "width_top": 0.1},
            "not of a square one",
        ),
        (
            {
                "shape": "square",
                "top_shape": "rectangle",
                "width": None,
                "height": None,
            },
            "needs both width_top and height_top",
        ),
    ],
)
def test_well_dimensions_rectangle_sides_are_checked(
    changes: dict[str, object], expected_message: str
) -> None:
    wells = {
        "pitch": 0.12776,
        "rows": 1,
        "columns": 1,
        "shape": "rectangle",
        "diameter": 0.0798,
        "width": 0.1221,
        "height": 0.0798,
        "depth": 0.0125,
        "bottom_shape": "flat",
    }
    with pytest.raises(ValidationError, match=expected_message):
        WellDimensions.model_validate(wells | changes)


def test_well_dimensions_row_and_column_pitch() -> None:
    wells = {
        "pitch": 0.012,
        "row_pitch": 0.012,
        "column_pitch": 0.036,
        "rows": 4,
        "columns": 3,
        "shape": "rectangle",
        "diameter": 0.001,
        "width": 0.004,
        "height": 0.001,
        "depth": 8e-05,
        "bottom_shape": "flat",
    }
    assert WellDimensions.model_validate(wells).column_pitch == 0.036
    with pytest.raises(ValidationError, match="given together"):
        WellDimensions.model_validate(wells | {"row_pitch": None})


def test_rectangle_definition_file() -> None:
    plate = lw.load_labware()["CELLTREAT_229101_1_well_plate"]
    wells = plate.well_dimensions

    assert plate.name == "CELLTREAT 229101 1 well"
    assert plate.number_of_wells == 1
    assert wells.shape == "rectangle"
    assert wells.width is not None
    assert wells.height is not None
    assert wells.diameter == min(wells.width, wells.height)
    assert wells.width < plate.outer_plate_dimensions.length
    assert wells.height < plate.outer_plate_dimensions.width


def test_well_dimensions_invalid_shape() -> None:
    """Test that invalid well shapes are rejected."""
    with pytest.raises(ValidationError) as exc_info:
        WellDimensions.model_validate(
            {
                "pitch": 0.009,
                "rows": 8,
                "columns": 12,
                "shape": "triangle",  # Invalid shape
                "diameter": 0.0064,
                "depth": 0.0107,
                "bottom_shape": "flat",
            }
        )

    error_message = str(exc_info.value)
    assert "shape" in error_message


def test_well_dimensions_invalid_bottom_shape() -> None:
    """Test that invalid bottom shapes are rejected."""
    with pytest.raises(ValidationError) as exc_info:
        WellDimensions.model_validate(
            {
                "pitch": 0.009,
                "rows": 8,
                "columns": 12,
                "shape": "circle",
                "diameter": 0.0064,
                "depth": 0.0107,
                "bottom_shape": "pyramid",  # Invalid bottom shape
            }
        )

    error_message = str(exc_info.value)
    assert "bottom_shape" in error_message


def test_well_dimensions_zero_rows_columns() -> None:
    """Test that zero rows/columns are handled."""
    # This should be allowed by Pydantic but caught by business logic
    wells = WellDimensions(
        pitch=0.009,
        rows=0,
        columns=0,
        shape="circle",
        diameter=0.0064,
        depth=0.0107,
        bottom_shape="flat",
    )

    assert wells.rows == 0
    assert wells.columns == 0


def test_valid_alignment_reference() -> None:
    """Test creating valid alignment reference."""
    alignment = AlignmentReference(
        origin_reference="A1 well center",
        offset_from_left_edge=0.01438,  # 14.38mm from left edge
        offset_from_top_edge=0.01124,  # 11.24mm from top edge
        z_reference="top surface of plate",
    )

    assert alignment.origin_reference == "A1 well center"
    assert alignment.offset_from_left_edge == 0.01438
    assert alignment.offset_from_top_edge == 0.01124
    assert alignment.z_reference == "top surface of plate"


def test_labware_creation() -> None:
    """Test creating a labware object with all required fields."""
    labware = Labware(
        name="Test Plate",
        number_of_wells=96,
        manufacturer="Test Manufacturer",
        author="Test Author",
        last_updated=datetime(2023, 1, 1, tzinfo=UTC),
        part_number="TEST001",
        web_reference="https://example.com",
        outer_plate_dimensions=OuterDimensions(
            length=0.12776,
            width=0.08548,
            height=0.01435,
        ),
        well_dimensions=WellDimensions(
            pitch=0.009,
            rows=8,
            columns=12,
            shape="circle",
            diameter=0.0064,
            depth=0.0107,
            bottom_shape="u",
        ),
        alignment_reference=AlignmentReference(
            origin_reference="A1 well center",
            offset_from_left_edge=0.01438,
            offset_from_top_edge=0.01124,
            z_reference="top surface of plate",
        ),
    )

    assert labware.name == "Test Plate"
    assert labware.number_of_wells == 96
    assert labware.manufacturer == "Test Manufacturer"
    assert labware.well_dimensions.rows == 8
    assert labware.well_dimensions.columns == 12
    assert labware.well_dimensions.bottom_shape == "u"


def test_valid_384_well_plate() -> None:
    """Test creating a complete 384-well plate definition."""
    outer_dims = OuterDimensions(length=0.12776, width=0.08548, height=0.01435)

    well_dims = WellDimensions(
        pitch=0.0045,
        rows=16,
        columns=24,
        shape="circle",
        diameter=0.0032,
        depth=0.0105,
        bottom_shape="flat",
    )

    alignment = AlignmentReference(
        origin_reference="A1 well center",
        offset_from_left_edge=0.01438,
        offset_from_top_edge=0.01124,
        z_reference="top surface of plate",
    )

    labware = Labware(
        name="SBS 384 well",
        number_of_wells=384,
        manufacturer="Ramona Optics",
        author="Ramona Optics",
        last_updated=datetime(2024, 1, 15, 12, 0, 0, tzinfo=UTC),
        part_number="RO-384-001",
        web_reference="https://www.ramonaoptics.com/labware/384-well",
        outer_plate_dimensions=outer_dims,
        well_dimensions=well_dims,
        alignment_reference=alignment,
        notes="Standard SBS 384-well plate for high-throughput screening",
    )

    assert labware.name == "SBS 384 well"
    assert labware.number_of_wells == 384
    assert labware.manufacturer == "Ramona Optics"
    assert labware.author == "Ramona Optics"

    assert labware.notes == "Standard SBS 384-well plate for high-throughput screening"

    # Test nested model access
    assert labware.outer_plate_dimensions.length == 0.12776
    assert labware.well_dimensions.rows == 16
    assert labware.well_dimensions.columns == 24
    assert labware.well_dimensions.bottom_shape == "flat"
    assert labware.alignment_reference.origin_reference == "A1 well center"


def test_labware_without_notes() -> None:
    """Test creating labware without optional notes field."""
    outer_dims = OuterDimensions(length=0.12776, width=0.08548, height=0.01435)
    well_dims = WellDimensions(
        pitch=0.009,
        rows=8,
        columns=12,
        shape="circle",
        diameter=0.0064,
        depth=0.0107,
        bottom_shape="u",
    )
    alignment = AlignmentReference(
        origin_reference="A1 well center",
        offset_from_left_edge=0.01438,
        offset_from_top_edge=0.01124,
        z_reference="top surface",
    )

    labware = Labware(
        name="SBS 96 well",
        number_of_wells=96,
        manufacturer="Test Manufacturer",
        author="Test Author",
        last_updated=datetime.now(UTC),
        part_number="TEST-96-001",
        web_reference="https://example.com",
        outer_plate_dimensions=outer_dims,
        well_dimensions=well_dims,
        alignment_reference=alignment,
        # notes is optional
    )

    assert labware.notes is None


def test_labware_well_count_consistency() -> None:
    """Test that well count matches rows * columns (business logic validation)."""
    outer_dims = OuterDimensions(length=0.12776, width=0.08548, height=0.01435)
    well_dims = WellDimensions(
        pitch=0.009,
        rows=8,
        columns=12,
        shape="circle",
        diameter=0.0064,
        depth=0.0107,
        bottom_shape="u",
    )
    alignment = AlignmentReference(
        origin_reference="A1 well center",
        offset_from_left_edge=0.01438,
        offset_from_top_edge=0.01124,
        z_reference="top surface",
    )

    # This creates a labware with inconsistent well count (should be 96, not 384)
    with pytest.raises(ValidationError):
        Labware(
            name="Inconsistent Plate",
            number_of_wells=384,  # Wrong count for 8x12 = 96 wells
            manufacturer="Test Manufacturer",
            author="Test Author",
            last_updated=datetime.now(UTC),
            part_number="TEST-INCONSISTENT",
            web_reference="https://example.com",
            outer_plate_dimensions=outer_dims,
            well_dimensions=well_dims,
            alignment_reference=alignment,
        )


def test_labware_serialization() -> None:
    """Test that labware can be serialized to dict and back."""
    outer_dims = OuterDimensions(length=0.12776, width=0.08548, height=0.01435)
    well_dims = WellDimensions(
        pitch=0.0045,
        rows=16,
        columns=24,
        shape="circle",
        diameter=0.0032,
        depth=0.0105,
        bottom_shape="flat",
    )
    alignment = AlignmentReference(
        origin_reference="A1 well center",
        offset_from_left_edge=0.01438,
        offset_from_top_edge=0.01124,
        z_reference="top surface of plate",
    )

    original_labware = Labware(
        name="Test Serialization Plate",
        number_of_wells=384,
        manufacturer="Test Manufacturer",
        author="Test Author",
        last_updated=datetime(2024, 1, 15, 12, 0, 0, tzinfo=UTC),
        part_number="TEST-SER-001",
        web_reference="https://test.com",
        outer_plate_dimensions=outer_dims,
        well_dimensions=well_dims,
        alignment_reference=alignment,
    )

    # Serialize to dict
    labware_dict = original_labware.model_dump()

    # Deserialize back to object
    restored_labware = Labware.model_validate(labware_dict)

    # Verify they're equivalent
    assert restored_labware.name == original_labware.name
    assert restored_labware.number_of_wells == original_labware.number_of_wells

    assert (
        restored_labware.well_dimensions.rows == original_labware.well_dimensions.rows
    )


def test_labware_json_serialization() -> None:
    """Test JSON serialization with datetime handling."""
    outer_dims = OuterDimensions(length=0.12776, width=0.08548, height=0.01435)
    well_dims = WellDimensions(
        pitch=0.009,
        rows=8,
        columns=12,
        shape="circle",
        diameter=0.0064,
        depth=0.0107,
        bottom_shape="u",
    )
    alignment = AlignmentReference(
        origin_reference="A1 well center",
        offset_from_left_edge=0.01438,
        offset_from_top_edge=0.01124,
        z_reference="top surface",
    )

    time = datetime(2024, 1, 15, 12, 30, 45, tzinfo=UTC)

    labware = Labware(
        name="JSON Test Plate",
        number_of_wells=96,
        manufacturer="JSON Manufacturer",
        author="JSON Author",
        last_updated=time,
        part_number="JSON-96-001",
        web_reference="https://json-test.com",
        outer_plate_dimensions=outer_dims,
        well_dimensions=well_dims,
        alignment_reference=alignment,
    )

    # Test JSON serialization
    json = labware.model_dump()
    assert isinstance(json, dict)
    assert json["name"] == "JSON Test Plate"
    assert json["last_updated"] == time

    # Test JSON deserialization
    restored_labware = Labware.model_validate(json)
    assert restored_labware.name == labware.name
    assert restored_labware.last_updated == labware.last_updated


def test_labware_validation_missing_fields() -> None:
    """Test labware validation with missing required fields."""
    # Test missing required fields
    with pytest.raises(ValidationError):
        Labware.model_validate(
            {
                "name": "Invalid Plate",
                # Missing required fields
            },
        )


def test_labware_validation_invalid_well_shape() -> None:
    """Test labware validation with invalid well shape."""
    # Test invalid well dimensions
    with pytest.raises(ValidationError):
        Labware(
            name="Test Plate",
            number_of_wells=96,
            manufacturer="Test Manufacturer",
            author="Test Author",
            last_updated=datetime(2023, 1, 1, tzinfo=UTC),
            part_number="TEST001",
            web_reference="https://example.com",
            outer_plate_dimensions=OuterDimensions(
                length=0.12776,
                width=0.08548,
                height=0.01435,
            ),
            well_dimensions=WellDimensions.model_validate(
                {
                    "pitch": 0.009,
                    "rows": 8,
                    "columns": 12,
                    "shape": "invalid_shape",  # Invalid shape
                    "diameter": 0.0064,
                    "depth": 0.0107,
                    "bottom_shape": "flat",
                }
            ),
            alignment_reference=AlignmentReference(
                origin_reference="A1 well center",
                offset_from_left_edge=0.01438,
                offset_from_top_edge=0.01124,
                z_reference="top surface of plate",
            ),
        )


def test_common_plate_formats() -> None:
    """Test that common plate formats can be represented."""
    # Test data for common formats
    plate_formats = [
        {"name": "6-well", "rows": 2, "columns": 3, "wells": 6, "pitch": 0.039},
        {"name": "12-well", "rows": 3, "columns": 4, "wells": 12, "pitch": 0.0225},
        {"name": "24-well", "rows": 4, "columns": 6, "wells": 24, "pitch": 0.016},
        {"name": "48-well", "rows": 6, "columns": 8, "wells": 48, "pitch": 0.0125},
        {"name": "96-well", "rows": 8, "columns": 12, "wells": 96, "pitch": 0.009},
        {"name": "384-well", "rows": 16, "columns": 24, "wells": 384, "pitch": 0.0045},
        {
            "name": "1536-well",
            "rows": 32,
            "columns": 48,
            "wells": 1536,
            "pitch": 0.00225,
        },
    ]

    for plate_format in plate_formats:
        outer_dims = OuterDimensions(length=0.12776, width=0.08548, height=0.01435)
        well_dims = WellDimensions(
            pitch=plate_format["pitch"],
            rows=plate_format["rows"],
            columns=plate_format["columns"],
            shape="circle",
            diameter=cast("float", plate_format["pitch"])
            * 0.7,  # Typical well diameter
            depth=0.01,
            bottom_shape="flat",
        )
        alignment = AlignmentReference(
            origin_reference="A1 well center",
            offset_from_left_edge=plate_format["pitch"],
            offset_from_top_edge=plate_format["pitch"],
            z_reference="top surface",
        )

        labware = Labware(
            name=f"SBS {plate_format['name']} plate",
            number_of_wells=plate_format["wells"],
            manufacturer="Test Suite",
            author="Test Suite",
            last_updated=datetime.now(UTC),
            part_number=f"TEST-{plate_format['wells']}-001",
            web_reference="https://test.com",
            outer_plate_dimensions=outer_dims,
            well_dimensions=well_dims,
            alignment_reference=alignment,
        )

        # Verify the plate was created successfully
        assert labware.number_of_wells == plate_format["wells"]
        assert labware.well_dimensions.rows == plate_format["rows"]
        assert labware.well_dimensions.columns == plate_format["columns"]

        # Business logic check: well count should match rows * columns
        calculated_wells = (
            labware.well_dimensions.rows * labware.well_dimensions.columns
        )
        assert calculated_wells == plate_format["wells"]


def test_physical_constraints_assumptions() -> None:
    """Test assumptions about physical constraints (for future validation)."""
    # These tests document expected behavior even if not enforced by Pydantic

    # Assumption: Well pitch should be larger than well diameter
    well_dims = WellDimensions(
        pitch=0.009,  # 9mm pitch
        rows=8,
        columns=12,
        shape="circle",
        diameter=0.0064,  # 6.4mm diameter (reasonable)
        depth=0.01,
        bottom_shape="u",
    )

    # This should be physically reasonable
    assert well_dims.pitch > well_dims.diameter

    # Test unreasonable case (diameter larger than pitch)
    unreasonable_wells = WellDimensions(
        pitch=0.005,  # 5mm pitch
        rows=8,
        columns=12,
        shape="circle",
        diameter=0.008,  # 8mm diameter (larger than pitch!)
        depth=0.01,
        bottom_shape="v",
    )

    # Pydantic allows this, but business logic should catch it
    assert unreasonable_wells.diameter > unreasonable_wells.pitch


@parametrize(
    'plate_file,expected_name,expected_wells,expected_rows,expected_columns',
    [
        ('SBS_96_well_plate.json', 'SBS 96 well', 96, 8, 12),
        ('SBS_384_well_plate.json', 'SBS 384 well', 384, 16, 24),
        ('SBS_1536_well_plate.json', 'SBS 1536 well', 1536, 32, 48),
        (
            'Akura_384_spheroid_microplate.json',
            'Akura 384 Spheroid Microplate',
            384,
            16,
            24,
        ),
        (
            'Akura_96_spheroid_microplate.json',
            'Akura 96 Spheroid Microplate',
            96,
            8,
            12,
        ),
        ('CellVis_24_well_plate.json', 'CellVis 24 well', 24, 4, 6),
        ('Corning_costar_6_well_plate.json', 'Corning Costar 6 well', 6, 2, 3),
        ('Corning_costar_12_well_plate.json', 'Corning Costar 12 well', 12, 3, 4),
        ('Corning_costar_24_well_plate.json', 'Corning Costar 24 well', 24, 4, 6),
        ('Watson_bio_24_well_plate.json', 'Watson Bio 24 well', 24, 4, 6),
        (
            'Watson_196-96FIS_96_well_plate.json',
            'Watson Bio Chimney-well 196-96FIS 96 well',
            96,
            8,
            12,
        ),
        ('TPP_92412_12_well_plate.json', 'TPP 92412 12 well', 12, 3, 4),
        ('Corning_3599_96_well_plate.json', 'Corning 3599 96 well', 96, 8, 12),
        ('Corning_3474_96_well_plate.json', 'Corning 3474 96 well ULA', 96, 8, 12),
        (
            'Corning_3300_96_well_plate.json',
            'Corning Costar 3300 96 well CellBIND',
            96,
            8,
            12,
        ),
        ('Corning_3610_96_well_plate.json', 'Corning 3610 96 well', 96, 8, 12),
        ('Corning_7007_96_well_plate.json', 'Corning Costar 7007 96 well', 96, 8, 12),
        ('Corning_3601_96_well_plate.json', 'Corning 3601 96 well', 96, 8, 12),
        ('Corning_3903_96_well_plate.json', 'Corning 3903 96 well', 96, 8, 12),
        (
            'Thermo_nunc_167008_96_well_plate.json',
            'Thermo Nunc 167008 96 well',
            96,
            8,
            12,
        ),
        (
            'Thermo_nunc_165218_1_well_plate.json',
            'Thermo Nunc OmniTray 165218 1 well',
            1,
            1,
            1,
        ),
        (
            'Thermo_nunc_264728_1_well_plate.json',
            'Thermo Nunc OmniTray 264728 1 well',
            1,
            1,
            1,
        ),
        (
            'Thermo_nunc_140156_1_well_plate.json',
            'Thermo Nunc OmniTray 140156 1 well',
            1,
            1,
            1,
        ),
        (
            'Thermo_nunc_165305_96_well_plate.json',
            'Thermo Nunc 165305 96 well',
            96,
            8,
            12,
        ),
        (
            'Thermo_nunc_142475_24_well_plate.json',
            'Thermo Nunc 142475 24 well',
            24,
            4,
            6,
        ),
        (
            'Thermo_nunc_142485_24_well_plate.json',
            'Thermo Nunc 142485 24 well',
            24,
            4,
            6,
        ),
        (
            'Greiner_670180_1_well_plate.json',
            'Greiner CELLSTAR OneWell 670180 1 well',
            1,
            1,
            1,
        ),
        (
            'Cellvis_P01-1.5H_1_well_plate.json',
            'Cellvis P01-1.5H 1 well',
            1,
            1,
            1,
        ),
        (
            'Cellvis_P384-1.5H-N_384_well_plate.json',
            'Cellvis P384-1.5H-N 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_655090_96_well_plate.json',
            'Greiner CELLSTAR 655090 96 well',
            96,
            8,
            12,
        ),
        ('Greiner_655161_96_well_plate.json', 'Greiner 655161 96 well', 96, 8, 12),
        (
            'Greiner_655180_96_well_plate.json',
            'Greiner CELLSTAR 655180 96 well',
            96,
            8,
            12,
        ),
        (
            'Revvity_phenoplate_96_well_plate.json',
            'Revvity PhenoPlate 96 well',
            96,
            8,
            12,
        ),
        (
            'Revvity_phenoplate_384_well_plate.json',
            'Revvity PhenoPlate 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_783092_1536_well_plate.json',
            'Greiner CELLSTAR 783092 1536 well',
            1536,
            32,
            48,
        ),
        (
            'Greiner_783892_1536_well_plate.json',
            'Greiner SensoPlate 783892 1536 well',
            1536,
            32,
            48,
        ),
        (
            'Greiner_788876_384_well_plate.json',
            'Greiner UV-Star 788876 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781090_384_well_plate.json',
            'Greiner CELLSTAR 781090 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781091_384_well_plate.json',
            'Greiner CELLSTAR 781091 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781092_384_well_plate.json',
            'Greiner CELLSTAR 781092 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781093_384_well_plate.json',
            'Greiner CELLSTAR 781093 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781095_384_well_plate.json',
            'Greiner 781095 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781096_384_well_plate.json',
            'Greiner 781096 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781097_384_well_plate.json',
            'Greiner 781097 384 well',
            384,
            16,
            24,
        ),
        (
            'Greiner_781098_384_well_plate.json',
            'Greiner CELLSTAR 781098 384 well',
            384,
            16,
            24,
        ),
        ('Genesee_25-105_6_well_plate.json', 'Genesee GenClone 25-105 6 well', 6, 2, 3),
        (
            'Genesee_25-107_24_well_plate.json',
            'Genesee GenClone 25-107 24 well',
            24,
            4,
            6,
        ),
        ('Corning_351146_6_well_plate.json', 'Corning Falcon 351146 6 well', 6, 2, 3),
        ('Corning_3527_24_well_plate.json', 'Corning Costar 3527 24 well', 24, 4, 6),
        (
            'Corning_3337_24_well_plate.json',
            'Corning Costar CellBIND 3337 24 well',
            24,
            4,
            6,
        ),
        (
            'Corning_353047_24_well_plate.json',
            'Corning Falcon 353047 24 well',
            24,
            4,
            6,
        ),
        ('Corning_353502_6_well_plate.json', 'Corning Falcon 353502 6 well', 6, 2, 3),
        ('Corning_3512_12_well_plate.json', 'Corning Costar 3512 12 well', 12, 3, 4),
        (
            'Corning_3336_12_well_plate.json',
            'Corning Costar CellBIND 3336 12 well',
            12,
            3,
            4,
        ),
        ('Corning_3335_6_well_plate.json', 'Corning Costar 3335 6 well', 6, 2, 3),
        ('Corning_3548_48_well_plate.json', 'Corning Costar 3548 48 well', 48, 6, 8),
        (
            'Corning_3338_48_well_plate.json',
            'Corning Costar CellBIND 3338 48 well',
            48,
            6,
            8,
        ),
        (
            'Corning_353078_48_well_plate.json',
            'Corning Falcon 353078 48 well',
            48,
            6,
            8,
            'Corning_353043_12_well_plate.json',
            'Corning Falcon 353043 12 well',
            12,
            3,
            4,
        ),
        (
            'InSphero_GRI3D-96IBI_96_well_plate.json',
            'InSphero Gri3D Imaging GRI3D-96IBI-S 96 well',
            96,
            8,
            12,
        ),
        (
            'InSphero_GRI3D-96P_96_well_plate.json',
            'InSphero Gri3D Plastic GRI3D-96P-S 96 well',
            96,
            8,
            12,
        ),
        ('TPP_92424_24_well_plate.json', 'TPP 92424 24 well', 24, 4, 6),
        ('TPP_92406_6_well_plate.json', 'TPP 92406 6 well', 6, 2, 3),
        (
            'Mimetas_4004-400-B_384_well_plate.json',
            'Mimetas OrganoPlate 3-lane 40 4004-400-B 384 well',
            384,
            16,
            24,
        ),
        (
            'Mimetas_6405-400-B_384_well_plate.json',
            'Mimetas OrganoPlate 3-lane 64 6405-400-B 384 well',
            384,
            16,
            24,
        ),
        (
            'Mimetas_6401-400-B_384_well_plate.json',
            'Mimetas OrganoPlate Graft 6401-400-B 384 well',
            384,
            16,
            24,
        ),
        (
            'Axion_M768-SPH-48B_48_well_plate.json',
            'Axion SpheroGuide MEA M768-SPH-48B 48 well',
            48,
            6,
            8,
        ),
        ('Corning_3764_384_well_plate.json', 'Corning 3764 384 well', 384, 16, 24),
        ('Ibidi_82426_24_well_plate.json', 'Ibidi mu-Plate 82426 24 well', 24, 4, 6),
        ('Ibidi_80636_6_well_plate.json', 'Ibidi mu-Plate 80636 6 well', 6, 2, 3),
        (
            'Matrigen_SW96_96_well_plate.json',
            'Matrigen Softwell SW96 96 well',
            96,
            8,
            12,
        ),
        (
            'Matrigen_SS24_24_well_plate.json',
            'Matrigen Softslip SS24 24 well',
            24,
            4,
            6,
        ),
        (
            'Corning_3830_384_well_plate.json',
            'Corning 3830 384 well spheroid',
            384,
            16,
            24,
        ),
        (
            'Corning_4520_96_well_plate.json',
            'Corning 4520 96 well spheroid',
            96,
            8,
            12,
        ),
        (
            'S-Bio_MS-9384U_384_well_plate.json',
            'S-Bio PrimeSurface MS-9384U 384 well',
            384,
            16,
            24,
        ),
        (
            'Thermo_nunc_150628_12_well_plate.json',
            'Thermo Nunc 150628 12 well multidish',
            12,
            3,
            4,
        ),
        (
            'Ramona_petri_dish_insert_30_mm.json',
            'Ramona Petri Dish Insert 30 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_35_mm.json',
            'Ramona Petri Dish Insert 35 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_40_mm.json',
            'Ramona Petri Dish Insert 40 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_45_mm.json',
            'Ramona Petri Dish Insert 45 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_50_mm.json',
            'Ramona Petri Dish Insert 50 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_55_mm.json',
            'Ramona Petri Dish Insert 55 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_60_mm.json',
            'Ramona Petri Dish Insert 60 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_65_mm.json',
            'Ramona Petri Dish Insert 65 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_70_mm.json',
            'Ramona Petri Dish Insert 70 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_75_mm.json',
            'Ramona Petri Dish Insert 75 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_80_mm.json',
            'Ramona Petri Dish Insert 80 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_85_mm.json',
            'Ramona Petri Dish Insert 85 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_90_mm.json',
            'Ramona Petri Dish Insert 90 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_petri_dish_insert_95_mm.json',
            'Ramona Petri Dish Insert 95 mm',
            1,
            1,
            1,
        ),
        (
            'Ramona_full_SBS_plate_scan_1_well_plate.json',
            'Ramona Full SBS Plate Scan 1 well',
            1,
            1,
            1,
        ),
        (
            'Xona_XC-SF150-X4_4_well_plate.json',
            'Xona XonaChip XC-SF150-X4 4 well',
            4,
            4,
            1,
        ),
        (
            'Ramona_Xona_chip_holder_3_well_plate.json',
            'Ramona Xona Chip Holder 3 well',
            3,
            1,
            3,
        ),
        (
            'Xona_XC-SF150-X4_in_Ramona_chip_holder_12_well_plate.json',
            'Xona XC-SF150-X4 in Ramona Chip Holder 12 well',
            12,
            4,
            3,
        ),
        (
            'Ramona_Xona_chip_holder_4_well_plate.json',
            'Ramona Xona Chip Holder 4 well',
            4,
            1,
            4,
        ),
        (
            'Xona_XC-SF150-X4_in_Ramona_chip_holder_16_well_plate.json',
            'Xona XC-SF150-X4 in Ramona Chip Holder 16 well',
            16,
            4,
            4,
        ),
    ],
)
def test_plate_definition_files_can_be_loaded(
    plate_file: str,
    expected_name: str,
    expected_wells: int,
    expected_rows: int,
    expected_columns: int,
) -> None:
    plate_definitions_path = Path(lw.__file__).parent / "definitions"
    plate_file_path = (plate_definitions_path / plate_file).resolve()

    assert plate_file_path.is_file(), f"Plate definition file {plate_file} not found"

    labware = Labware.model_validate_json_file(plate_file_path)

    assert labware.name == expected_name
    assert labware.number_of_wells == expected_wells
    assert labware.well_dimensions.rows == expected_rows
    assert labware.well_dimensions.columns == expected_columns

    calculated_wells = labware.well_dimensions.rows * labware.well_dimensions.columns
    assert calculated_wells == expected_wells

    assert labware.manufacturer
    assert labware.author
    assert labware.part_number
    assert labware.web_reference
    assert labware.last_updated

    assert labware.outer_plate_dimensions.length > 0
    assert labware.outer_plate_dimensions.width > 0
    assert labware.outer_plate_dimensions.height > 0

    assert labware.well_dimensions.pitch > 0
    assert labware.well_dimensions.diameter > 0
    assert labware.well_dimensions.depth > 0
    assert labware.well_dimensions.shape in ["circle", "square", "rectangle", "other"]
    assert labware.well_dimensions.bottom_shape in ["flat", "u", "v"]

    assert labware.alignment_reference.origin_reference == "A1 well center"
    assert labware.alignment_reference.offset_from_left_edge >= 0
    assert labware.alignment_reference.offset_from_top_edge >= 0
    assert labware.alignment_reference.z_reference


@pytest.mark.parametrize(
    "plate_file",
    sorted((Path(lw.__file__).parent / "definitions").glob("*.json")),
    ids=lambda path: path.name,
)
def test_every_definition_file_validates(plate_file: Path) -> None:
    Labware.model_validate_json_file(plate_file)


def test_definition_files_name_the_schema_version() -> None:
    definitions = Path(lw.__file__).parent / "definitions"
    for plate_file in definitions.glob("*.json"):
        assert json.loads(plate_file.read_text())["$schema"] == SCHEMA_URL, (
            plate_file.name
        )


def test_published_schema_matches_the_model() -> None:
    # Regenerate with:
    # python -c "import json; from labware.schema import json_schema; print(json.dumps(json_schema(), indent=2))" > labware/labware.v1.schema.json  # noqa: E501
    published = Path(lw.__file__).parent / "labware.v1.schema.json"
    assert json.loads(published.read_text()) == json_schema()
