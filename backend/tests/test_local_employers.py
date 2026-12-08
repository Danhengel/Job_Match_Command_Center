from app.services import local_employers as local

def test_radius():
    assert local.distance_miles(*local.CENTER)==0
    assert local.distance_miles(27.77,-82.64)<25
    assert local.distance_miles(28.10,-81.95)>25

def test_fdic_deduplicates_branches(monkeypatch):
    import json
    rows=[{"data":{"NAME":"Example Bank","CERT":123,"LATITUDE":27.95,"LONGITUDE":-82.46}},{"data":{"NAME":"Example Bank","CERT":123,"LATITUDE":27.99,"LONGITUDE":-82.46}},{"data":{"NAME":"Outside Bank","CERT":124,"LATITUDE":29,"LONGITUDE":-82.46}}]
    monkeypatch.setattr(local,"_download",lambda *a,**k:json.dumps({"data":rows}).encode())
    result=local.fdic_banks()
    assert len(result)==1
    assert result[0]["local_offices"]==2

def test_dbpr_only_active_businesses(monkeypatch):
    monkeypatch.setattr(local,"zip_points",lambda:{"33602":local.CENTER,"33801":(28.10,-81.95)})
    def record(code,name,zip_code,status="A"):
        return ",".join([code,name,"","CQ","","","","Tampa","FL",zip_code,"Hillsborough","123","C",status])
    data="\n".join([record("2502","Example LLC","33602"),record("2502","Inactive LLC","33602","I"),record("2501","Individual","33602").replace(",CQ,",",SL,"),record("2502","Outside LLC","33801")])
    monkeypatch.setattr(local,"_download",lambda *a,**k:data.encode())
    assert [x["name"] for x in local.real_estate_firms()]==["Example LLC"]


def test_boundary_city_is_not_confirmed_local():
    from app.services.search_scope import location_bucket
    assert location_bucket("Sarasota, FL",False,"Tampa, FL")=="unverified"
    assert location_bucket("Plant City, FL",False,"Tampa, FL")=="unverified"
    assert location_bucket("Tampa, FL",False,"Tampa, FL")=="local"
    assert location_bucket("Chicago, IL",False,"Tampa, FL")=="outside"


def test_dbpr_descriptive_codes_match_live_csv(monkeypatch):
    monkeypatch.setattr(local,"zip_points",lambda:{"33602":local.CENTER})
    csv_data = '"2502 Real Estate Corporation","TEST COMPANY LLC","","CQ RE Corp.","","","","TAMPA","FL","33602","Hillsborough","123","Current","Active","", "17-MAR-00","31-MAR-28","","","",""\n'
    csv_data += '"2502 Real Estate Corporation","INACTIVE COMPANY","","CQ RE Corp.","","","","TAMPA","FL","33602","Hillsborough","124","Invol Inactive","Active"\n'
    monkeypatch.setattr(local,"_download",lambda *a,**k:csv_data.encode())
    assert [row["name"] for row in local.real_estate_firms()]==["TEST COMPANY LLC"]


def test_census_tigerweb_zip_points(monkeypatch):
    import json
    records=[{"attributes":{"ZCTA5":str(33600+i),"INTPTLAT":"+27.9475","INTPTLON":"-82.4584"}} for i in range(25)]
    monkeypatch.setattr(local,"_download",lambda *a,**k:json.dumps({"features":records}).encode())
    assert local.zip_points()["33602"]==local.CENTER

def test_incomplete_tigerweb_is_not_success(monkeypatch):
    import json
    import pytest
    monkeypatch.setattr(local,"_download",lambda *a,**k:json.dumps({"features":[],"exceededTransferLimit":True}).encode())
    with pytest.raises(ValueError):
        local.zip_points()


def test_credit_union_branch_join(monkeypatch):
    import json
    manifest={"datasets":[{"name":"ncua-5300","file_csv":"ncua-5300-2026-06.csv","rows":2,"as_of":"2026-06"},{"name":"ncua-branches","file_csv":"ncua-branches-2026-06.csv","rows":3,"as_of":"2026-06"}]}
    charter="charter,name_as_filed\n1,Example CU\n2,Outside CU\n"
    offices="charter,state,zip\n1,FL,33602\n1,FL,33602\n2,FL,33801\n"
    def download(url,*args,**kwargs):
        if url==local.CU_MANIFEST:
            return json.dumps(manifest).encode()
        return (charter if "5300" in url else offices).encode()
    monkeypatch.setattr(local,"_download",download)
    monkeypatch.setattr(local,"zip_points",lambda:{"33602":local.CENTER,"33801":(28.1,-81.95)})
    result=local.credit_unions()
    assert len(result)==1
    assert result[0]["name"]=="Example CU"
    assert result[0]["local_offices"]==2


def test_ofr_business_import(monkeypatch):
    import io,zipfile
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as archive:
        archive.writestr("business.csv","Business Name,State,Zip Code,License Status\nExample Lender LLC,FL,33602,Active\nOutside Lender LLC,FL,33801,Active\nInactive Lender LLC,FL,33602,Inactive\nExample Lender LLC,FL,33602,Approved\n")
    monkeypatch.setattr(local,"_download",lambda *a,**k:buf.getvalue())
    monkeypatch.setattr(local,"zip_points",lambda:{"33602":local.CENTER,"33801":(28.1,-81.95)})
    rows=local.ofr_entities("Mortgage lender")
    assert len(rows)==1
    assert rows[0]["name"]=="Example Lender LLC"
    assert rows[0]["local_offices"]==2
