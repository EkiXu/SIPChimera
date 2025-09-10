import hashlib
from constant import TESTCASE_DIR
from generator import Tree
from os import path
from datetime import datetime,timezone,timedelta
import base64
import gzip

def gen_random_string(length):
    import random
    import string
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

def calculate_ha1(username, realm, password):
    if isinstance(password, bytes):
        password = password.decode()
    if isinstance(username, bytes):
        username = username.decode()
    if isinstance(realm, bytes):
        realm = realm.decode()
    ha1_str = f"{username}:{realm}:{password}"
    ha1 = hashlib.md5(ha1_str.encode()).hexdigest()
    return ha1

def calculate_ha2(method, uri):
    if isinstance(method, bytes):
        method = method.decode()
    if isinstance(uri, bytes):
        uri = uri.decode()
    ha2_str = f"{method}:{uri}"
    ha2 = hashlib.md5(ha2_str.encode()).hexdigest()
    return ha2

def calculate_response(ha1, nonce, nc, cnonce, qop, ha2):
    if isinstance(ha1, bytes):
        ha1 = ha1.decode()
    if isinstance(nonce, bytes):
        nonce = nonce.decode()
    if isinstance(nc, bytes):
        nc = nc.decode()
    if isinstance(cnonce, bytes):
        cnonce = cnonce.decode()
    if isinstance(qop, bytes):
        qop = qop.decode()
    if isinstance(ha2, bytes):
        ha2 = ha2.decode()
    response_str = f"{ha1}:{nonce}:{nc}:{cnonce}:{qop}:{ha2}"
    response = hashlib.md5(response_str.encode()).hexdigest()
    return response

def calculate_auth(username:str, password:str, realm:str, method:str, uri:str, nonce:str,**kwargs) -> str:
    nc = "00000001"
    qop = "auth"
    cnonce = "aIl8m-Q2wXEN35KS"

    if isinstance(uri, bytes):
        uri = uri.decode()

    if isinstance(nonce,bytes):
        nonce = nonce.decode()


    ha1 = calculate_ha1(username, realm, password)
    ha2 = calculate_ha2(method, uri)

    if kwargs.get("no_cnonce",False) is True:
        response = hashlib.md5(f"{ha1}:{nonce}:{ha2}".encode()).hexdigest()
        auth_header = 'Digest realm="' + realm + '", nonce="' + nonce + '", username="' + username + '", uri="' + uri + '", response="' + response + '"'
    else:
        response = calculate_response(ha1, nonce, nc, cnonce, qop, ha2)
        auth_header = 'Digest realm="' + realm + '", nonce="' + nonce + '", username="' + username + '", uri="' + uri + '", response="' + response + '", cnonce="' + cnonce + '",nc=' + nc + ', qop=' + qop

    if kwargs.get("algorithm") is not None:
        if isinstance(kwargs.get("algorithm"), bytes):
            algorithm = kwargs["algorithm"].decode()
        auth_header += ', algorithm=' + algorithm

    if kwargs.get("opaque") is not None:
        if isinstance(kwargs.get("opaque"), bytes):
            opaque = kwargs["opaque"].decode()
        auth_header += ', opaque="' + opaque + '"'

    return auth_header


def get_cpim_msg(**kwargs) -> str:
    body_msg = f"""From: <sip:{kwargs.get("fake_sender")}@{kwargs.get("sip_server")}>
To: <sip:{kwargs.get("receiver")}@{kwargs.get("sip_server")}>

Content-Type: text/plain
Content-Length: {len(kwargs.get('msg'))}

{kwargs.get('msg')}""".replace("\n","\r\n")

    msg = f"Content-Type: message/cpim\r\n"
    msg += f"Content-Length: {len(body_msg)}\r\n"
    msg += f"\r\n{body_msg}"

    return msg

def get_text_msg(**kwargs) -> str:
    msg = "Content-Type: text/plain\r\n"
    msg += f"Content-Length: {len(kwargs.get('msg'))}\r\n"
    msg += f"\r\n{kwargs.get('msg')}"

    return msg

def default_msg(**kwargs) -> str:
    if kwargs.get("testcase") is not None:
        test_case:Tree = kwargs.get("testcase")
        msg = f"||"
        if kwargs.get("seed_id") is not None:
            msg += kwargs.get('seed_id') + " "
        if isinstance(test_case, Tree):
            gzipped = gzip.compress(test_case.serialize().encode())
        elif isinstance(test_case, bytes):
            gzipped = gzip.compress(test_case)
        else:
            raise ValueError("Invalid Testcase")
        msg += base64.b64encode(gzipped).decode('utf-8')
        tz_utc_8 = timezone(timedelta(hours=8))
        time_stamp = datetime.strftime(datetime.now(tz_utc_8),'%Y-%m-%d %H:%M:%S')
        msg += f" {time_stamp}"
        msg += "||"

        return msg
    else:
        return f"Hello World! {datetime.strftime(datetime.now(),' %Y-%m-%d %H:%M:%S')}||"


def save_testcase(testcase:Tree,status_code:int,client_side:bool):
    data = testcase.serialize()
    raw_data = testcase.dump()
    case_hash = hashlib.md5(data.encode()).hexdigest()
    filename = case_hash + " - "  + str(status_code) + "client" if client_side else "server"
    with open(path.join(TESTCASE_DIR, filename+ '.json')) as f:
        f.write(data)
    with open(path.join(TESTCASE_DIR, filename+ '.json'), 'wb') as f:
        f.write(raw_data)


