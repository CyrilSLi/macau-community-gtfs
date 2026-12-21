# Built-in modules:
import csv, json, os, re
from zipfile import ZipFile

# Third-party modules:
import shapefile, xlrd
from pyproj import Proj, Transformer

zip_file = ZipFile ("ExportShapeFile.zip")
os.makedirs("gtfs", exist_ok=True)

agency = {}
routes = {}
stops = {}
translations = []

def write_file(filename, data):
    if isinstance(data, dict):
        data = list(data.values())
    with open(f"gtfs/{filename}.csv", "w") as f:
        writer = csv.DictWriter(f, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)

get_file = lambda path: zip_file.open((i for i in zip_file.namelist() if path in i).__next__())
pole = shapefile.Reader(shp=get_file("BUS_POLE.shp"), dbf=get_file("BUS_POLE.dbf"), shx=get_file("BUS_POLE.shx"))
network = shapefile.Reader(shp = get_file("ROUTE_NETWORK.shp"), dbf=get_file("ROUTE_NETWORK.dbf"), shx=get_file("ROUTE_NETWORK.shx"))
route_seq = xlrd.open_workbook(file_contents=get_file("BUS_ROUTE_SEQ.xls").read()).sheet_by_index(0)
to_wgs = Transformer.from_proj(Proj("EPSG:8433"), Proj("EPSG:4326"), always_xy=True).transform



stop_groups, pole_to_alias = {}, {}
format_stop_id = lambda x: re.search(r"\w+", x).group().replace("_", "/")
for i in pole.shapeRecords():
    wgs_point = to_wgs(*i.shape.points[0])
    record = i.record.as_dict()

    pole_id = format_stop_id(record["P_ALIAS"])
    pole_to_alias[record["POLE_ID"]] = pole_id
    stop_id = format_stop_id(record["ALIAS"])

    stops[pole_id] = {
        "stop_id": pole_id,
        "stop_name": record["P_NAME"],
        "location_type": 0,
        "parent_station": stop_id,
        "stop_lon": wgs_point[0],
        "stop_lat": wgs_point[1]
    }

    stop_groups.setdefault(stop_id, {
        "stop_id": stop_id,
        "stop_name": record["NAME"],
        "location_type": 1,
        "stop_lon": [],
        "stop_lat": []
    })
    stop_groups[stop_id]["stop_lon"].append(wgs_point[0])
    stop_groups[stop_id]["stop_lat"].append(wgs_point[1])

    translations.extend([{
        "table_name": "stops",
        "field_name": "stop_name",
        "record_id": record["P_ALIAS"],
        "language": "en",
        "translation": record["NAME_EN"]
    }, {
        "table_name": "stops",
        "field_name": "stop_name",
        "record_id": record["P_ALIAS"],
        "language": "pt-MO",
        "translation": record["NAME_POR"]
    }, {
        "table_name": "stops",
        "field_name": "stop_name",
        "record_id": record["ALIAS"],
        "language": "en",
        "translation": record["NAME_EN"]
    }, {
        "table_name": "stops",
        "field_name": "stop_name",
        "record_id": record["ALIAS"],
        "language": "pt-MO",
        "translation": record["NAME_POR"]
    }])
for i in stop_groups.values():
    i["stop_lon"] = sum(i["stop_lon"]) / len(i["stop_lon"])
    i["stop_lat"] = sum(i["stop_lat"]) / len(i["stop_lat"])
    stops[i["stop_id"]] = i


agency_urls = {
    "TCM": "https://www.tcm.com.mo/",
    "Transmac": "https://www.transmac.com.mo/"
}
directions, shape_segs, route_ids = {}, {}, {}
keys = route_seq.row_values(0)
format_route_name = lambda x: " ".join(x.split())
for row in range(1, route_seq.nrows):
    row_dict = dict(zip(keys, route_seq.row_values(row)))

    if row_dict["COMPANY_NAME_EN"] not in agency:
        agency[row_dict["COMPANY_NAME_EN"]] = {
            "agency_id": row_dict["COMPANY_NAME_EN"],
            "agency_name": row_dict["COMPANY_NAME"],
            "agency_timezone": "Asia/Macau",
            "agency_url": agency_urls[row_dict["COMPANY_NAME_EN"]],
        }
        translations.extend([{
            "table_name": "agency",
            "field_name": "agency_name",
            "record_id": row_dict["COMPANY_NAME_EN"],
            "language": "en",
            "translation": row_dict["COMPANY_NAME_EN"]
        }, {
            "table_name": "agency",
            "field_name": "agency_name",
            "record_id": row_dict["COMPANY_NAME_EN"],
            "language": "pt-MO",
            "translation": row_dict["COMPANY_NAME_POR"]
        }])

    if row_dict["POLE_ID"] == "" and row_dict["NETWORK_ID"] != "": # Shape segment
        shape_segs.setdefault(row_dict["ROUTE_ID"], []).append(
            (int(row_dict["SEQ"]), int(row_dict["NETWORK_ID"]))
        )

    elif row_dict["NETWORK_ID"] == "" and row_dict["POLE_ID"] != "": # Stop
        if row_dict["ROUTE_NO"] not in routes:
            routes[row_dict["ROUTE_NO"]] = {
                "route_id": row_dict["ROUTE_NO"],
                "agency_id": list(agency).index(row_dict["COMPANY_NAME_EN"]),
                "route_short_name": row_dict["ROUTE_NO"],
                "route_long_name": format_route_name(row_dict["NAME"]),
                "route_type": 3
            }
            translations.extend([{
                "table_name": "routes",
                "field_name": "route_long_name",
                "record_id": row_dict["ROUTE_NO"],
                "language": "en",
                "translation": format_route_name(row_dict["NAME_EN"])
            }, {
                "table_name": "routes",
                "field_name": "route_long_name",
                "record_id": row_dict["ROUTE_NO"],
                "language": "pt-MO",
                "translation": format_route_name(row_dict["NAME_POR"])
            }])
            
        directions.setdefault(row_dict["DIRECTION"], []).append(
            (int(row_dict["SEQ"]), pole_to_alias[int(row_dict["POLE_ID"])])
        )
    else:
        raise ValueError("Exactly one of NETWORK_ID and POLE_ID must be present.")

print(directions)

write_file("agency", agency)
write_file("routes", routes)
write_file("stops", stops)
write_file("translations", translations)