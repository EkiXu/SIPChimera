import socket
import ssl
import threading
import traceback
import time
import re
import asyncio
from queue import Queue,PriorityQueue
from shutil import copyfile
from os import path
from threading import Lock
import base64
import gzip

from loguru import logger

from scheduler import SipScheduler

from .TestInput import TestInput

from .SipMessage import SipResponse,SipRequest,parse_msg,parse_digest_header_value,parse_to_header_value, parse_contact_header_value,parse_via_header_value
from .SDPMessage import SDPMessage

from utils import gen_random_string, calculate_ha1, calculate_ha2, calculate_response,calculate_auth

from constant import __FAKESENDER__,__SENDER__,__AUTHHEADER__,__DUMMYHEADERS__


# UDP Client
class SipClient:

    def __init__(self, sip_server, sip_port, **kwargs):
        self.sip_server = sip_server
        self.domain = kwargs.get("domain",sip_server)
        self.sip_port = sip_port
        self.protocol = kwargs.get("protocol","UDP")

        #self.sock.setblocking(False)
        self.local_ip = ""
        self.local_port = 0
        self.default_headers = {}
        self.seq_id = 1
        self.time_out = kwargs.get("time_out",None)
        self.username = ""
        self.auth_username = None
        self.password = ""
        self.fake_sender = kwargs.get("fake_sender","admin")
        self.fuzzed_message:dict[str,int] = {}
        self.send_pause_time = kwargs.get("send_pause_time",2)
        self.target_clients:list[str] = kwargs.get("target_clients",[])
        self.sending_queue = Queue()
        self.fuzzing_queue = PriorityQueue()

        self.success_count = 0

        self.tested_count = 0

        self.fuzz_start_time = None
        self.fuzz_end_time = None


        self.no_cnonce = kwargs.get("no_cnonce",False)
        self.sync_lock = Lock()
        self.register_contact = None


        #self.connect()

    def set_auth(self,username:str,password:str,auth_username:str=None):
        self.username = username
        self.password = password
        if auth_username:
            self.auth_username = auth_username
        else:
            self.auth_username = self.username

        self.sender = self.username


    def reconnect(self):
        logger.info("Reconnecting to SIP server")
        self.sock.close()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.connect()

    def connect(self,ssl_on=False):
        if ssl_on:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
            self.sock = ssl_context.wrap_socket(self.sock)
        else:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if self.time_out:
            self.sock.settimeout(self.time_out)
        self.sock.connect((self.sip_server, self.sip_port))
        self.local_ip = self.sock.getsockname()[0]
        self.local_port = self.sock.getsockname()[1]
        self.call_id = gen_random_string(10)
        self.default_headers = {

            "Supported": "replaces, outbound, gruu, path, record-aware",
            # Need to accpet both text/plain and application/sdp
            "Accept": "application/sdp\r\nAccept: text/plain",
            #"Accept": "text/plain",
            # Contact: "winjitsi" <sip:winjitsi@172.17.233.144:12792;transport=udp;registering_acc=172_17_233_150>;expires=600
            "Contact": f"<sip:{self.username}@{self.local_ip}:{self.local_port};transport={self.protocol.lower()}>",
            #"Max-Forwards": "70",
            # kamailio will add this header automatically
            "User-Agent": "Linphone-Desktop/5.2.6 (MDI) osx/15.0 Qt/5.15.2 LinphoneSDK/5.3.72",
            "Max-Forwards":"70",
            #"Expires":"6000",
            "Call-ID": self.call_id,
        }

    def flush_call_sequence(self):
        self.call_id = gen_random_string(10)
        self.default_headers["Call-ID"] = self.call_id
        self.seq_id = 1

    def send(self, message:bytes):
        if self.local_port == 0:
            raise Exception("Socket not connected")
        logger.debug(f"Sending SIP message: \n{message.decode()}")
        try:
            if isinstance(message, str):
                message = message.encode()
            if self.protocol == "UDP":
                self.sock.send(message)
                #self.sock.sendto(message, (self.sip_server, self.sip_port))
            else:
                self.sock.sendall(message)
        except BrokenPipeError:
            logger.error("Broken Pipe")
            self.reconnect()
            #self.send_sip_raw_request(message)

        self.seq_id += 1


    def recv(self) -> bytes:
        #TODO: automatically extract one response based on content-length header
        logger.debug("Receiving SIP response")
        data = b''
        content_length = None
        start_packet_flag = False
        time_out_flag = False
        while True:
            try:
                if self.protocol == "UDP":
                    part, _ = self.sock.recvfrom(4096)
                else:
                    part = self.sock.recv(4096)
            except socket.timeout:
                logger.warning("Socket timeout")
                #time.sleep(1)
                time_out_flag = True
                break
            if part:
                #TODO: more eligant way to extract content-length
                if (not start_packet_flag) and ( not part.startswith(b"SIP/2.0")):
                    continue
                elif (not start_packet_flag):
                    start_packet_flag = True
                data += part
                if content_length is None:
                    # try to extract content-length from received data
                    if b'Content-Length: ' in data:
                        # extract content-length value
                        start = data.index(b'Content-Length: ') + len(b'Content-Length: ')
                        end = data.index(b'\r\n', start)
                        content_length = int(data[start:end])
                        # calculate total target length: current received length + content-length specified length
                        total_length = data.index(b'\r\n\r\n') + 4 + content_length
                if content_length is not None and len(data) >= total_length:
                    # if content-length is specified and received data reaches target length, stop receiving
                    break
            else:
                # 
                break
        logger.debug(f"\r\nresponse: {data.decode()}")
        if not data and not time_out_flag:
            logger.error("No data received")
            logger.warning("Reconnecting to SIP server")
            self.reconnect()
        return data

    def markup_message(self,original_msg:bytes,**kwargs) -> bytes:

        raw_packet = original_msg

        raw_packet = raw_packet.replace(__FAKESENDER__,self.fake_sender.encode())
        raw_packet = raw_packet.replace(__SENDER__,self.sender.encode())

        headers = self.default_headers.copy()

        call_id = kwargs.get("call_id",None)
        via = kwargs.get("via",None)
        receiver = kwargs.get("receiver",None)

        if call_id:
            headers["Call-ID"] = call_id
        if receiver:
            headers["To"] = f"<sip:{kwargs.get("receiver")}@{self.domain}>"
        if not via:
            headers["Via"] = f"SIP/2.0/{self.protocol} {self.local_ip}:{self.local_port};branch=z9hG4bK{gen_random_string(10)};rport"


        headers_str = b""
        for key, value in headers.items():
            headers_str += f"{key}: {value}\r\n".encode()

        method = kwargs.get("method","MESSAGE")
        seq_id = kwargs.get("seq_id",self.seq_id)


        headers_str += f"CSeq: {seq_id} {method}\r\n".encode()

        if kwargs.get("auth_header",None):
            auth_header = kwargs.get("auth_header")
            if isinstance(auth_header,str):
                auth_header = auth_header.encode()
            raw_packet:bytes = raw_packet.replace(__AUTHHEADER__,auth_header)
        else:
            raw_packet = raw_packet.replace(__AUTHHEADER__+b"\r\n",b"")

        raw_packet = raw_packet.replace(__DUMMYHEADERS__,headers_str[:-2])

        return raw_packet

    def sip_request_message(self, method:str,uri:str,headers:dict[str,str]=None, body:bytes=None) -> bytes:

        if isinstance(uri, bytes):
            uri = uri.decode()

        message = f"{method} {uri} SIP/2.0\r\n"
        #logger.debug(f"{headers}")
        if not headers:
            for key, value in self.default_headers.items():
                message += f"{key}: {value}\r\n"
            message += f"CSeq: {self.seq_id} {method}\r\n"
        else:

            for key, value in headers.items():
                # TODO better way to handle this
                message += f"{key}: {value}\r\n"

            if "CSeq" not in headers:
                message += f"CSeq: {self.seq_id} {method}\r\n"
            if "Via" not in headers:
                message += f"Via: SIP/2.0/{self.protocol} {self.local_ip}:{self.local_port};branch=z9hG4bK{gen_random_string(10)};rport\r\n"
        # if need_auth:
        #     message += __AUTHHEADER__.decode() + "\r\n"

        if body:
            message += f"Content-Length: {len(body)}\r\n\r\n"
            if isinstance(body, bytes):
                message = message.encode() + body
            else:
                message += body
        else:
            message += "Content-Length: 0\r\n\r\n"

        if isinstance(message, str):
            message = message.encode()

        return message

    def sync_register(self,expires=6000,extra_headers={}) -> SipResponse:
        with self.sync_lock:
            self.default_headers["Contact"] =  f"<sip:{self.username}@{self.local_ip}:{self.local_port};transport={self.protocol.lower()}>;expires={expires}"
            headers = self.default_headers.copy()
            headers["From"] = f"<sip:{self.username}@{self.domain}>;tag=callernumber1"
            headers["To"] = f"<sip:{self.username}@{self.domain}>"

            headers["Allow"] = "INVITE, ACK, CANCEL, BYE, NOTIFY, REFER, MESSAGE, OPTIONS, INFO, SUBSCRIBE"
            headers["Supported"] = "replaces, norefersub, extended-refer, timer, sec-agree, outbound, path, X-cisco-serviceuri"

            headers["Expires"] = "60"

            headers.pop("Accept",None)

            if extra_headers:
                headers.update(extra_headers)

            method = "REGISTER"
            uri = f"sip:{self.domain};transport={self.protocol.upper()}"

            self.send(self.sip_request_message(method,uri,headers))

            res = parse_msg(self.recv())
            
            if res is None:
                logger.error("No response received")
                return res

            if res.status_code == 200:
                logger.info("Register success")
                return res


            auth_name = self.auth_username if self.auth_username else self.username

            #logger.debug("Real Auth Name: " + auth_name)

            if res.status_code == 401:
                auth_header = res.headers[b"WWW-Authenticate"]
                parse_dict = parse_digest_header_value(auth_header)
                realm = parse_dict[b"realm"].decode()
                nonce = parse_dict[b"nonce"].decode()


                auth_header = calculate_auth(auth_name,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce,algorithm=parse_dict.get(b"algorithm",None))

                headers["Authorization"] = auth_header

                self.send(self.sip_request_message(method,uri,headers))

                res = parse_msg(self.recv())
                if res.status_code == 200:
                    logger.info("Register success")
                    self.register_contact = res.headers[b"Contact"].decode()
                    logger.info(f"Register contact: {self.register_contact}")
                    return res

            if res.status_code == 407:
                parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
                logger.debug(f"Proxy-Authenticate: {parse_dict}")
                realm = parse_dict[b"realm"].decode()
                nonce = parse_dict[b"nonce"].decode()
                auth_header = calculate_auth(auth_name,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce,algorithm=parse_dict.get(b"algorithm",None))
                headers["Proxy-Authorization"] = auth_header

                self.send(self.sip_request_message(method,uri,headers))

                res = parse_msg(self.recv())

            if res.status_code == 200:
                logger.info("Register success")
                self.register_contact = res.headers[b"Contact"].decode()
                logger.info(f"Register contact: {self.register_contact}")
                #self.sync_lock.release()
                return res

            if res.status_code == 503:
                logger.error("Service unavailable")
                return res

            #self.sync_lock.release()
            return res

    def sync_message(self, to_user, message,extra_headers=None):
        with self.sync_lock:
            headers = self.default_headers.copy()
            #headers["From"] = f"<sip:{self.username}@{self.domain}>;tag=callernumber1"
            headers["To"] = f"<sip:{to_user}@{self.domain}>"

            if extra_headers:
                headers.update(extra_headers)
            method = "MESSAGE"
            uri = f"sip:{to_user}@{self.domain}"

            self.send(self.sip_request_message(method,uri,headers,body=message))

            res = parse_msg(self.recv())
            if res.status_code == 200:
                logger.info("Message success")
                return res

            auth_name = self.auth_username if self.auth_username else self.username

            if res.status_code == 407:
                parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
                realm = parse_dict[b"realm"].decode()
                nonce = parse_dict[b"nonce"].decode()
                auth_header = calculate_auth(auth_name,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None))
                headers["Proxy-Authorization"] = auth_header

                self.send(self.sip_request_message(method,uri,headers,body=message))

                res = parse_msg(self.recv())
                if res.status_code in [200,202]:
                    logger.info("Message success")
                    return res
                else:
                    logger.error("Message failed")
                    return res
            if res.status_code == 401:
                parse_dict = parse_digest_header_value(res.headers[b"WWW-Authenticate"])
                realm = parse_dict[b"realm"].decode()
                nonce = parse_dict[b"nonce"].decode()
                auth_header = calculate_auth(auth_name,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None))
                headers["Authorization"] = auth_header

                self.send(self.sip_request_message(method,uri,headers,body=message))

                res = parse_msg(self.recv())
                if res.status_code == 200 or res.status_code == 202:
                    logger.info("Message success")
                    return res
                else:
                    logger.error("Message failed")
                    return res


            return res

    def sync_raw_send(self,method,uri, original_message:bytes):
        with self.sync_lock:
            message = self.markup_message(original_message)
            try:
                # TODO: better way to handle this
                self.send(message)
                msg = parse_msg(self.recv())
                max_reauth = 3
                while msg.status_code == 407 and max_reauth > 0:
                    max_reauth -= 1
                    parse_dict = parse_digest_header_value(msg.headers[b"Proxy-Authenticate"])
                    realm = parse_dict[b"realm"].decode()
                    nonce = parse_dict[b"nonce"].decode()
                    auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None))
                    auth_header = "Proxy-Authorization: " + auth_header
                    call_id = gen_random_string(10)
                    authed_message = self.markup_message(original_message,auth_header=auth_header,call_id=call_id)
                    self.send(authed_message)
                    msg = parse_msg(self.recv())
                #self.sync_auth_send(method,uri,message)
            except Exception as e:
                traceback.print_exc()
                        # TODO safe thread delete
                        #self.remove_client(client)

    def get_sdp_message(self):
        sdp_message = f"v=0\r\n" \
                      f"o=admin233 0 0 IN IP4 {self.local_ip}\r\n" \
                      f"s=Talk\r\n" \
                      f"c=IN IP4 {self.local_ip}\r\n" \
                      f"t=0 0\r\n" \
                      f"m=audio {self.local_port} RTP/AVP 0\r\n" \
                      f"a=rtpmap:0 PCMU/8000\r\n"
        return sdp_message.encode()

    def sync_get_digest(self,method,uri,body,extra_headers=None):
        with self.sync_lock:
            headers = self.default_headers.copy()
            if extra_headers:
                headers.update(extra_headers)
            self.send(self.sip_request_message(method,uri,headers,body))
            res = parse_msg(self.recv())
            assert res.status_code == 407
            parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
            return parse_dict

    def refer(self,to_user,extra_headers={}):
        headers = self.default_headers.copy()
        headers["CSeq"] = f"{self.seq_id} REFER"
        headers["Supported"] = "replaces, norefersub, extended-refer, timer, sec-agree, outbound, path, X-cisco-serviceuri"
        headers["Referred-By"] = f"<sip:{self.username}@{self.domain}>"
        headers["Refer-To"] = f"<sip:{self.username}@{self.domain}>"
        headers["Event"] = "refer"

        if extra_headers:
            headers.update(extra_headers)
        

        method = "REFER"
        uri = f"sip:{to_user}@{self.domain}"

        message = self.sip_request_message(method,uri,headers)

        self.send(message)

        res = parse_msg(self.recv())

        if res.status_code == 200:
            logger.info("Refer success")
            return res
        elif res.status_code == 407:
            parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
            realm = parse_dict[b"realm"].decode()
            nonce = parse_dict[b"nonce"].decode()
            auth_header = calculate_auth(self.auth_username,self.password,realm,"REFER",f"sip:{to_user}@{self.domain}",nonce,opaque=parse_dict.get(b"opaque",None))
            headers["Proxy-Authorization"] = auth_header
            self.send(self.sip_request_message(method,uri,headers))
            res = parse_msg(self.recv())
            if res.status_code == 200:
                logger.info("Refer success")
                return res
            else:
                logger.error("Refer failed")
                return res
        else:
            logger.error("Refer failed")
            return res

    def sync_invite(self, to_user,extra_headers={},**kwargs):
        with self.sync_lock:
            headers = self.default_headers.copy()

        #headers["From"] = f"<sip:admin@{self.domain}>;tag=callernumber1"

            if extra_headers:
                headers.update(extra_headers)

            if "Call-ID" not in extra_headers:
                self.call_id = gen_random_string(10)
                headers["Call-ID"] = self.call_id

            if "From" not in headers and not kwargs.get("no_from",False):
                headers["From"] = f"<sip:{self.username}@{self.domain}>;tag=callernumber1"
            #headers["P-Preferred-Identity"] = f"<sip:{self.username}@{self.domain}>"
            if "To" not in headers:
                headers["To"] = f"<sip:{to_user}@{self.domain}>"
            if "Content-Type" not in headers:
                headers["Content-Type"] = "application/sdp"


            method = "INVITE"
            uri = f"sip:{to_user}@{self.domain};transport=UDP"



            sdp_message = """v=0
o=sipclient 0 0 IN IP4 192.168.77.133
s=-
c=IN IP4 192.168.77.133
t=0 0
m=audio 5000 RTP/AVP 0
""".replace("\n","\r\n")


            self.send(self.sip_request_message(method,uri,headers,body=sdp_message))

            res = parse_msg(self.recv())
            if res is None:
                logger.error("No response received")
                return
            #assert res is not None

            if res.status_code == 407:
                parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
                realm = parse_dict[b"realm"].decode()
                nonce = parse_dict[b"nonce"].decode()
                auth_header = calculate_auth(self.username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce)

                headers["Proxy-Authorization"] = auth_header

                if kwargs.get("extra_auth_header"):
                    headers["Proxy-Authorization"] =  "Digest " + kwargs.get("extra_auth_header") +auth_header[7:]

                if kwargs.get("custom_auth_header"):
                    headers["Proxy-Authorization"] =  kwargs.get("custom_auth_header")

                self.send(self.sip_request_message(method,uri,headers,body=sdp_message))

                res = parse_msg(self.recv())

            if res.status_code == 401:
                parse_dict = parse_digest_header_value(res.headers[b"WWW-Authenticate"])
                realm = parse_dict[b"realm"].decode()
                nonce = parse_dict[b"nonce"].decode()
                auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce)
                headers["Authorization"] = auth_header

                self.send(self.sip_request_message(method,uri,headers,body=sdp_message))

                res = parse_msg(self.recv())

            if res.status_code == 486:
                #raise Exception("Call already exists")
                invite_cseq = int(res.headers[b"CSeq"].decode().split(" ")[0])
                invite_via = res.headers[b"Via"].decode()
                call_id = res.headers[b"Call-ID"].decode()
                self.cancel(to_user,invite_cseq,invite_via,call_id)
                
                recv_limit = 2
                while recv_limit > 0:
                    tmp_res = parse_msg(self.recv())
                    if tmp_res.status_code == 0:
                        break
                    if int(tmp_res.headers[b"CSeq"].decode().split(" ")[0]) == invite_cseq:
                        recv_limit -= 1
                time.sleep(30)
                # if recv_limit == 0:
                #     raise Exception("Call already exists")

                self.send(self.sip_request_message(method,uri,headers,body=sdp_message))

                res = parse_msg(self.recv())
            
            # if res.status_code == 486:
            #     raise Exception("Call already exists")

            if not res.status_code in [100,180,200]:
                logger.error(f"Invite failed: {res.status_code}")
                return res


            trying_flag = False

            invite_cseq = None
            invite_via = None
            call_id = None

            if res.status_code == 100:
                logger.info("Invite success")
                trying_flag = True
                max_loop = 10
                count = 0
                invite_cseq = int(res.headers[b"CSeq"].decode().split(" ")[0])
                invite_via = res.headers[b"Via"].decode()
                call_id = res.headers[b"Call-ID"].decode()


                if kwargs.get("update") is not None:
                    logger.info("Sending update request")
                    res = self.update(to_user,body=sdp_message,extra_headers=kwargs.get("update_headers",{}))
                    # if res.status_code == 180:
                    #     logger.info("Update success")
                    # else:
                    #     logger.error("Update failed")
                elif kwargs.get("reinvite") is not None:
                    logger.info("Sending reinvite request")
                    res = self.sync_invite(to_user,extra_headers=kwargs.get("reinvite_headers",{}))

                elif kwargs.get("refer") is not None:
                    logger.info("Sending refer request")
                    res = self.refer(to_user,extra_headers=kwargs.get("refer_headers",{}))
                elif kwargs.get("before_establish_recall_func") is not None:
                    before_establish_recall_func = kwargs.get("before_establish_recall_func")
                    res = before_establish_recall_func(self,to_user,extra_headers,res)
                    # if res.status_code == 180:
                    #     logger.info("Reinvite success")
                    # else:
                    #     logger.error("Reinvite failed")

                
                while count < max_loop:
                    count += 1
                    try:
                        res = parse_msg(self.recv())
                        assert res is not None
                    except:
                        logger.debug("Timeout")
                        continue

                    logger.debug(f"Received SIP response: {res.status_code}")

                    #self.ack(to_user,self.seq_id,extra_headers=extra_headers)

                    if res.status_code == 180:
                        call_id = res.headers[b"Call-ID"].decode()
                        self.ack(to_user,invite_cseq,call_id,extra_headers=extra_headers)
                        break

                    if res.status_code == 603:
                        logger.info("Declined")
                        #self.cancel(to_user,invite_cseq,invite_via,call_id,extra_headers=extra_headers)
                        break
                    
                    if res.status_code == 486:
                        logger.info("Call already exists")
                        invite_cseq = int(res.headers[b"CSeq"].decode().split(" ")[0])
                        invite_via = res.headers[b"Via"].decode()
                        call_id = res.headers[b"Call-ID"].decode()
                        break

                    if res.status_code == 400:
                        logger.error("Bad request")
                        #self.cancel(to_user,invite_cseq,invite_via,call_id,extra_headers=extra_headers)
                        break

                    
                    if res.status_code == 407:
                        parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
                        realm = parse_dict[b"realm"].decode()
                        nonce = parse_dict[b"nonce"].decode()
                        auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None)
                                                    ,no_cnonce=self.no_cnonce)
                        headers["Proxy-Authorization"] = auth_header

                        self.send(self.sip_request_message(method,uri,headers,body=sdp_message))
                    if res.status_code == 408:
                        logger.error("Request timeout")
                        #self.cancel(to_user,invite_cseq,invite_via,call_id,extra_headers=extra_headers)
                        break

                    if res.status_code == 183 or res.status_code == 200:
                        
                        break
                    



                #self.bye(to_user,self.seq_id)
            if res.status_code == 180:
                logger.info("session start")


                if not trying_flag:
                    if kwargs.get("update") is not None:
                        logger.info("Sending update request")
                        res = self.update(to_user,body=sdp_message,extra_headers=kwargs.get("update_headers",{}))
                    elif kwargs.get("reinvite") is not None:
                        logger.info("Sending reinvite request")
                        res = self.sync_invite(to_user,extra_headers=kwargs.get("reinvite_headers",{}))

                if kwargs.get("after_establish_recall_func") is not None:
                    after_establish_recall_func = kwargs.get("after_establish_recall_func")
                    res = after_establish_recall_func(self,to_user,extra_headers,res)
          


                if invite_cseq is None or invite_via is None or call_id is None:
                    invite_cseq = int(res.headers[b"CSeq"].decode().split(" ")[0])
                    invite_via = res.headers[b"Via"].decode()
                    call_id = res.headers[b"Call-ID"].decode()
            if kwargs.get("auto_cancel") is not None and kwargs.get("auto_cancel") is False:
                return res
            

            self.cancel(to_user,invite_cseq,invite_via,call_id,extra_headers=extra_headers)
            recv_limit = 2
            while recv_limit > 0:
                tmp_res = parse_msg(self.recv())
                if tmp_res.status_code == 0:
                    break
                if int(tmp_res.headers[b"CSeq"].decode().split(" ")[0]) == invite_cseq:
                    recv_limit -= 1
            #logger.info(f"fianl res: {res.status_code}")
            return res

    '''
    CANCEL request needs to match the previous INVITE request, including the following fields:
    Call-ID
    From
    To
    Via
    CSeq (the method of CSeq needs to be CANCEL, but the sequence number is the same as the CSeq of INVITE)
    '''
    def cancel(self, to_user,cseq,via,call_id, extra_headers=None):
        headers = self.default_headers.copy()
        
        headers["From"] = f"<sip:{self.username}@{self.domain}>;tag=callernumber1"
        #headers["P-Preferred-Identity"] = f"<sip:{self.username}@{self.domain}>"
        headers["To"] = f"<sip:{to_user}@{self.domain}>"
        if extra_headers:
            headers.update(extra_headers)

        headers["Via"] = via
        headers["CSeq"] = f"{cseq} CANCEL"
        headers["Call-ID"] = call_id
        method = "CANCEL"
        uri = f"sip:{to_user}@{self.domain}"
        
        self.send(self.sip_request_message(method,uri,headers))

    def bye(self, to_user,cseq,extra_headers=None):
        headers = self.default_headers.copy()
        headers["CSeq"] = f"{cseq} BYE"
        method = "BYE"
        uri = f"sip:{to_user}@{self.domain}"
        if extra_headers:
            headers.update(extra_headers)
        self.send(self.sip_request_message(method,uri,headers))

    def ack(self, to_user,cseq,call_id,extra_headers=None):
        headers = self.default_headers.copy()
        headers["CSeq"] = f"{cseq} ACK"
        headers["Call-ID"] = call_id
        method = "ACK"
        uri = f"sip:{to_user}@{self.domain}"
        if extra_headers:
            headers.update(extra_headers)
        self.send(self.sip_request_message(method,uri,headers))
        #return res

    def update(self,to_user,body:bytes=None,extra_headers=None):
        headers = self.default_headers.copy()
        headers["From"] = f"<sip:{self.username}@{self.domain}>;tag=callernumber1"
        # headers["From"] = f"<sip:{}@{self.domain}>;tag=callernumber1"
        headers["To"] = f"<sip:{to_user}@{self.domain}>"
        headers["Call-ID"] = self.call_id
        method = "UPDATE"
        uri = f"sip:{to_user}@{self.domain}"
        if extra_headers:
            headers.update(extra_headers)
        self.send(self.sip_request_message(method,uri,headers,body=body))
        res = parse_msg(self.recv())

        if res.status_code == 407:
            parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
            realm = parse_dict[b"realm"].decode()
            nonce = parse_dict[b"nonce"].decode()
            auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce)
            headers["Proxy-Authorization"] = auth_header
            self.send(self.sip_request_message(method,uri,headers,body=body))
            res = parse_msg(self.recv())

        if res.status_code == 401:
            parse_dict = parse_digest_header_value(res.headers[b"WWW-Authenticate"])
            realm = parse_dict[b"realm"].decode()
            nonce = parse_dict[b"nonce"].decode()
            auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce)
            headers["Authorization"] = auth_header
            self.send(self.sip_request_message(method,uri,headers,body=body))
            res = parse_msg(self.recv())

        return res

    def sync_publish(self,user,body:bytes=None,extra_headers=None):
        headers = self.default_headers.copy()
        headers["From"] = f"<sip:admin@{self.domain}>;tag=callernumber1"
        headers["To"] = f"<sip:{user}@{self.domain}>"
        headers["Call-ID"] = self.call_id
        method = "PUBLISH"
        uri = f"sip:{user}@{self.domain}"

        if extra_headers:
            headers.update(extra_headers)

        if body is None:
            body = f"""<?xml version="1.0" encoding="UTF-8"?>
    <presence xmlns="urn:ietf:params:xml:ns:pidf" entity="sip:{user}@{self.domain}">
    <tuple id="1234567890abcdef">
        <status>
        <basic>open</basic>
        </status>
        <contact priority="0.8">sip:{user}@{self.domain}</contact>
    </tuple>
    </presence>"""
            
        self.send(self.sip_request_message(method,uri,headers,body=body))
        res = parse_msg(self.recv())

        if res.status_code == 407:
            parse_dict = parse_digest_header_value(res.headers[b"Proxy-Authenticate"])
            realm = parse_dict[b"realm"].decode()
            nonce = parse_dict[b"nonce"].decode()
            auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce)
            headers["Proxy-Authorization"] = auth_header
            self.send(self.sip_request_message(method,uri,headers,body=body))
            res = parse_msg(self.recv())
        if res.status_code == 401:
            parse_dict = parse_digest_header_value(res.headers[b"WWW-Authenticate"])
            realm = parse_dict[b"realm"].decode()
            nonce = parse_dict[b"nonce"].decode()
            auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None),no_cnonce=self.no_cnonce)
            headers["Authorization"] = auth_header
            self.send(self.sip_request_message(method,uri,headers,body=body))
            res = parse_msg(self.recv())

        return res

    def sync_deregister(self,registered_contact = None):
        with self.sync_lock:
            if registered_contact is None:
                registered_contact = self.register_contact

            headers = self.default_headers.copy()
            headers["From"] = f"<sip:{self.username}@{self.domain}>;tag=callernumber1"
            headers["To"] = f"<sip:{self.username}@{self.domain}>"
            method = "REGISTER"
            uri = f"sip:{self.domain}"
            registered_contact = re.sub(r"expires=\d+","expires=0",registered_contact)

            headers["Contact"] = registered_contact
            headers["Expires"] = "0"

            self.send(self.sip_request_message(method,uri,headers))

            res = parse_msg(self.recv())
            if res.status_code == 401:
                parse_dict = parse_digest_header_value(res.headers[b"WWW-Authenticate"])
                realm = parse_dict[b"realm"].decode()
                nonce = parse_dict[b"nonce"].decode()
                auth_header = calculate_auth(self.auth_username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None))
                headers["Authorization"] = auth_header

                self.send(self.sip_request_message(method,uri,headers))

                res = parse_msg(self.recv())

            if res.status_code == 200:
                logger.info("Deregister success")
                return True

    def get_msrp_sdp_message(self):
        '''
            c=IN IP4 atlanta.example.com
            m=message 7654 TCP/MSRP *
            a=accept-types:text/plain
            a=path:msrp://atlanta.example.com:7654/jshA7weztas;tcp
        '''
        MSRP_SERVER = "msrp://172.17.233.204:7654/;tcp"

        sdp_message = f"v=0\r\n" \
                      f"m=message 7654 TCP/MSRP *\r\n" \
                      f"a=accept-types:text/plain\r\n" \
                      f"a=path:{MSRP_SERVER}\r\n"

        return sdp_message.encode()

    def msrp_send(self, to_user, message):
        headers = self.default_headers.copy()

        headers["From"] = f"<sip:{self.username}@{self.domain}>;tag=callernumber1"
        #headers["P-Preferred-Identity"] = f"<sip:{self.username}@{self.domain}>"
        headers["To"] = f"<sip:{to_user}@{self.domain}>"
        headers["Content-Type"] = "application/sdp"

        method = "INVITE"
        uri = f"sip:{to_user}@{self.domain}"
        sdp_message = self.get_msrp_sdp_message()

        self.send(self.sip_request_message(method,uri,headers,body=sdp_message))
        recv = parse_msg(self.recv())
        if recv.status_code == 407:
            parse_dict = parse_digest_header_value(recv.headers[b"Proxy-Authenticate"])
            realm = parse_dict[b"realm"].decode()
            nonce = parse_dict[b"nonce"].decode()
            auth_header = calculate_auth(self.username,self.password,realm,method,uri,nonce,opaque=parse_dict.get(b"opaque",None))
            headers["Proxy-Authorization"] = auth_header
            self.send(self.sip_request_message(method,uri,headers,body=message))
            recv = parse_msg(self.recv())


    # def send_thread(self):
    #     logger.info("Starting SIP Server writing thread")
    #     while True:
    #         try:
    #             message = None
    #             if not self.sending_queue.empty():
    #                 message = self.sending_queue.get()
    #             if message:
    #                 self.tested_count += 1

    #                 from constant import TEST_AMOUNT_LIMIT

    #                 if self.tested_count >= TEST_AMOUNT_LIMIT:
    #                     end_time = time.time()
    #                     logger.info(f"Total time: {end_time - self.fuzz_start_time}")
    #                     logger.info(f"Total messages sent: {self.tested_count}")
    #                     logger.info(f"Total messages sent per second: {self.tested_count / (end_time - self.fuzz_start_time)}")
    #                     logger.info(f"Total success: {self.success_count}")
    #                     break

    #                 self.send(message)
    #                 #logger.info(f"Sending message: {message}")
    #         except Exception as e:
    #             traceback.print_exc()
    #         time.sleep(self.send_pause_time)

    def fuzz_thread(self,fuzz_scheduler:SipScheduler):
        logger.info("Starting SIP Server fuzzing thread")
       # FIX Fuzzing MESSAGE SEQUENCE
        success_count = 0
        fuzz_count = 0
        while True:
            res = None
            if not self.fuzzing_queue.empty():
                fuzz_message:TestInput = self.fuzzing_queue.get()
                fuzz_count += 1
                logger.info(f"Fuzzing No.{fuzz_count} message")

                if fuzz_message.method == "TESTEND":
                    logger.info("Received TESTEND message, stopping fuzzing thread")
                    logger.info(f"Total success: {success_count}")
                    break

                if fuzz_message.type == "call":
                    tree_data = fuzz_message.seed.tree.serialize()
                    tree_data = gzip.compress(tree_data.encode())
                    tree_data = base64.b64encode(tree_data)
                    logger.info(f"Fuzzing call seed: {tree_data.decode()}")

                try:
                    sample_success_count = 0
                    for receiver in fuzz_message.receivers:
                        if fuzz_message.method == "MESSAGE":
                            res = self.sync_message(receiver,extra_headers=fuzz_message.headers,message=fuzz_message.body)
                        #fuzz_scheduler.feedback_with_resp(fuzz_message.seed,res)
                        
                        elif fuzz_message.method == "INVITE":
                            res = self.sync_invite(receiver,extra_headers=fuzz_message.headers)
                            #fuzz_scheduler.feedback_with_resp(fuzz_message.seed,res)
                        elif fuzz_message.method == "REINVITE":
                            res = self.sync_invite(receiver,reinvite_headers=fuzz_message.headers,reinvite=True)
                            #fuzz_scheduler.feedback_with_resp(fuzz_message.seed,res)
                        elif fuzz_message.method == "UPDATE":
                            res = self.sync_invite(receiver,update_headers=fuzz_message.headers,update=True)
                        elif fuzz_message.method == "REFER":
                            if fuzz_message.headers.get("Refer-To") is None:
                                fuzz_message.headers["Refer-To"] = f"<sip:{fuzz_message.fake_sender}@{self.domain}>"
                            if fuzz_message.headers.get("Refer-By") is None:
                                fuzz_message.headers["Refer-By"] = f"<sip:{fuzz_message.fake_sender}@{self.domain}>"
                            res = self.sync_invite(receiver,refer_headers=fuzz_message.headers,refer=True)
                            #fuzz_scheduler.feedback_with_resp(fuzz_message.seed,res)
                        elif fuzz_message.method == "REGISTER":
                            res = self.sync_register(expires=10,extra_headers=fuzz_message.headers)
                            fuzz_scheduler.feedback_with_resp(fuzz_message.seed,res)
                            if fuzz_message.type == "call":
                                res = self.sync_invite(receiver,extra_headers={"From": f"<sip:{fuzz_message.fake_sender}@{self.domain}>"})
                            elif fuzz_message.type == "text":
                                self.sync_message(receiver,extra_headers={"From": f"<sip:{fuzz_message.fake_sender}@{self.domain}>"},message=fuzz_message.body)
                                #fuzz_scheduler.feedback_with_resp(fuzz_message.call_id,res)
                            else:
                                raise ValueError(f"Invalid type: {fuzz_message.type}")
                        elif fuzz_message.method == "PUBLISH":
                            res = self.sync_register(expires=10)
                            res = self.sync_publish(fuzz_message.fake_sender,extra_headers=fuzz_message.headers)
                            
                            if fuzz_message.type == "call":
                                res = self.sync_invite(receiver,extra_headers={"From": f"<sip:{fuzz_message.fake_sender}@{self.domain}>"})
                            elif fuzz_message.type == "text":
                                res = self.sync_message(receiver,extra_headers={"From": f"<sip:{fuzz_message.fake_sender}@{self.domain}>"},message=fuzz_message.body)
                            
                            #fuzz_scheduler.feedback_with_resp(fuzz_message.seed,res)
                        if res is not None:
                            sample_success_count += 1 if res.status_code in [200,201,202,180,183] else 0
                    success_count += sample_success_count
                    fuzz_scheduler.feedback(fuzz_message.seed,sample_success_count)
                except Exception as e:
                    logger.error(f"Error: {e}")
                    traceback.print_exc()

