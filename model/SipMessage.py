from loguru import logger
import traceback

def parse_via_header_value(header_value:bytes)->dict[bytes,bytes]:
    '''
    Via: SIP/2.0/UDP 172.17.233.150;branch=z9hG4bK-524288-1---524288-1;rport=5060;received=172.17.233.150
    '''
    result:dict[bytes,bytes] = {}
    value = header_value.strip()
    value = value.split(b";")
    for item in value:
        if b"=" in item:
            key, value = item.split(b"=")
            result[key] = value

    logger.info(f"via: {result}")
    return result

def parse_contact_header_value(header_value:bytes)->dict[bytes,bytes]:
    '''
    <sip:winlinphone@172.17.233.150;gr=urn:uuid:3d6d5eb9-666e-47bd-9658-f084c4e035a5>;+sip.instance="<urn:uuid:3d6d5eb9-666e-47bd-9658-f084c4e035a5>";+org.linphone.specs="lime"
    '''

    result:dict[bytes,bytes] = {}
    value = header_value.strip()

    contact = header_value[header_value.find(b"<"):]
    contact = contact[:contact.find(b">")+1]

    logger.debug(f"contact: {contact}")

    value = header_value[len(contact):]



    uri = contact[1:-1]

    uri = uri.split(b";")[0]

    result[b"uri"] = uri

    logger.debug(f"uri: {uri}")

    values = value.split(b";")


    for item in values:
        if item.startswith(b"+"):
            key = item[:item.index(b"=")]
            value = item[item.index(b"=")+1:]
            result[key] = value


    return result



def parse_digest_header_value(header_value:bytes)->dict[bytes,bytes]:
    '''
    Digest realm="202.112.47.68", qop="auth", nonce="11ab95bec22face54fbae49f81fb1ff85f6970a8"
                                qop="auth,auth-int"
    '''

    value = header_value.strip()
    #print(value)
    if value.startswith(b"Digest"):
        value = value[len(b"Digest "):]

    value = value.split(b",")
    result:dict[bytes,bytes] = {}
    last_key = None
    for item in value:
        try:
            item = item.strip()
            key = item[:item.index(b"=")]
            value = item[item.index(b"=")+1:]
        except ValueError as e:
            if item.endswith(b"\""):
                result[last_key] += b"," + item[:-1]
                continue
            else:
                logger.error(f"{item} Error: {e}")
                raise e
        result[key] = value.strip(b" \"")
        last_key = key
        #if result[key].startswith(b'"') and result[key].endswith(b'"'):
        #    result[key] = result[key][1:-1]
    return result


def parse_to_header_value(header_value:bytes)->bytes:
    '''
    <sip:mdi2@202.112.47.66>;tag=3979781435-1784819149
    return mdi2
    '''
    value = header_value.strip()
    receiver = value.split(b";")[0].strip(b"<>")
    receiver = receiver.split(b"@")[0].split(b":")[-1]
    return receiver



class SipRequest:
    def __init__(self, message:bytes = None):
        self.message = message
        self.version = None
        self.method:bytes = None
        self.uri:str = None
        self.headers:dict[bytes,bytes] = {}
        self.body:bytes = None
        if message:
            self.parse()

    def parse(self):
        if len(self.message) < 5:
            return

        try:
            '''REGISTER sip:202.112.47.68 SIP/2.0'''
            first_line = self.message[:self.message.index(b"\r\n")]
            self.method, self.uri, self.version = first_line.split(b" ")

            headers = self.message[len(first_line)+2:]
            comsumed_length = len(first_line)+2
            headers = headers[:headers.index(b"\r\n\r\n")]
            comsumed_length += len(headers)+4
            headers = headers.split(b"\r\n")
            for header in headers:
                if header == b"":
                    break
                # key, value = line.split(b": ")

                try:
                    if header.find(b": ") == -1:
                        split_index = header.index(b":")
                    else:
                        split_index = header.index(b": ")
                    key = header[:split_index]
                    value = header[split_index+2:]
                    self.headers[key] = value
                except ValueError as e:
                    logger.error(f"Error: {e}")
                    logger.error(f"raw message: {header}")
                    '''
                        case 1:
                        From: token
                            token <sip:anything@202.112.47.68>;token=token;token
                    '''
                    continue
            if b"Content-Length" in self.headers:
                content_length = int(self.headers[b"Content-Length"])
                self.body = self.message[-content_length:]
            else:
                self.body = self.message[comsumed_length:]
        except Exception as e:
            logger.error(self.message)
            raise e

    def __repr__(self) -> str:
        return f"SipResponse({self.version} {self.method} {self.headers} {self.body})"




class SipResponse:
    def __init__(self, message:bytes=None):
        self.message = message
        self.version = None
        self.status_code:int = None
        self.headers:dict[bytes,bytes] = {}
        self.body:bytes = None
        if message is None:
            self.status_code = 0
            return
        self.parse()

    def parse(self):
        try:
            # splitlines() will split by \r\n, \n, \r
            lines = self.message.splitlines()
            if len(lines) < 2:
                return
            first_line = lines[0]
            self.version, self.status_code = first_line.split(b" ")[:2]
            self.status_code = int(self.status_code)

            headers = self.message[len(first_line)+2:]
            comsumed_length = len(first_line)+2
            headers = headers[:headers.index(b"\r\n\r\n")]
            comsumed_length += len(headers)+4
            # splitlines() will split by \r\n, \n, \r
            headers = headers.splitlines()
            last_header_key = ""
            for header in headers:
                if header == b"":
                    break
                # key, value = line.split(b": ")

                try:
                    if header.find(b":") == -1:
                        self.headers[last_header_key] += header
                        continue
                    if header.find(b": ") == -1:
                        self.headers[last_header_key] += header
                        continue
                    split_index = header.index(b": ")
                    key = header[:split_index]
                    if len(header) <= split_index+2:
                        value = b""
                    else:
                        value = header[split_index+2:]
                    self.headers[key] = value
                    last_header_key = key
                except ValueError as e:
                    # case 2:
                    #if 
                    
                    logger.error(f"Error: {e}")
                    traceback.print_exc()
                    logger.error(f"raw message: {self.message}")



                    '''
                        case 1:
                        From: token
                            token <sip:anything@202.112.47.68>;token=token;token
                        case 2:
                             qop="auth,auth-int"
                        case 3:
                            From: 
                             <sip:11>
                    '''
                    continue
            if b"Content-Length" in self.headers:
                content_length = int(self.headers[b"Content-Length"])
                self.body = self.message[-content_length:]
            else:
                self.body = self.message[comsumed_length:]
        except Exception as e:
            print(self.message)
            raise e

    def __repr__(self) -> str:
        return f"SipResponse({self.version} {self.status_code} {self.headers} {self.body})"


def parse_msg(message:bytes):
    if len(message) <= 2:
        logger.warning(f"maybe heart beat: {message}")
        return SipResponse()

    if message.startswith(b"SIP/"):
        return SipResponse(message)
    else:
        return SipRequest(message)

