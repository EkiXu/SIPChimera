import re
from loguru import logger


class SDPMessage:
    def __init__(self, sdp_text=None):
        """
        Initialize SDPMessage object.
        :param sdp_text: SDP text (optional)
        """
        self.version = "0"
        self.origin = None
        self.session_name = ""
        self.connection_info = None
        self.time = "0 0"
        self.media = []

        if sdp_text:
            self.parse(sdp_text)

    def parse(self, sdp_text:bytes):
        """
        Parse SDP text and fill object attributes.
        :param sdp_text: SDP text
        """
        current_media = None

        for line in sdp_text.strip().split(b"\n"):
            line = line.strip(b' \r')
            key, value = line.split(b"=", 1)

            if key == b"v":
                self.version = value
            elif key == b"o":
                self.origin = value
            elif key == b"s":
                self.session_name = value
            elif key == b"c":
                self.connection_info = value
            elif key == b"t":
                self.time = value
            elif key == b"m":
                if current_media:
                    self.media.append(current_media)
                media_type, port, proto, *formats = value.split()
                current_media = {
                    "type": media_type.decode(),
                    "port": int(port.decode()),
                    "protocol": proto.decode(),
                    "formats": [f.decode() for f in formats],
                    "attributes": {}
                }
            elif key == b"a" and current_media:
                attr, *attr_value = value.split(b":", 1)
                attr_value = attr_value[0] if attr_value else None
                current_media["attributes"][attr] = attr_value

        if current_media:
            self.media.append(current_media)

    def to_text(self):
        """
        Convert SDP object to SDP text.
        :return: SDP text
        """
        lines = [
            f"v={self.version}",
            f"o={self.origin}",
            f"s={self.session_name}",
            f"c={self.connection_info}",
            f"t={self.time}"
        ]

        for media in self.media:
            media_line = f"m={media['type']} {media['port']} {media['protocol']} {' '.join(media['formats'])}"
            lines.append(media_line)
            for attr, value in media["attributes"].items():
                if value is not None:
                    lines.append(f"a={attr}:{value}")
                else:
                    lines.append(f"a={attr}")

        return "\n".join(lines)

    def get_ip(self) -> str:
        """
        Extract IP address from connection information.
        :return: IP address string
        winlinphone 2613 3637 IN IP4 172.17.233.144
        """
        if self.connection_info:
            rule = re.compile(r"IN IP4 (\d+\.\d+\.\d+\.\d+)")
            match = rule.search(self.connection_info.decode())
            ip = match.group(1)

            return ip

        return None

    def get_media(self, media_type):
        """
        Get media description by media type.
        :param media_type: media type (e.g. "audio" or "video")
        :return: media description dictionary or None
        """
        return next((m for m in self.media if m["type"] == media_type), None)

    def add_media(self, media_type, port, protocol, formats, attributes=None):
        """
        Add a media description.
        :param media_type: media type
        :param port: port number
        :param protocol: protocol type
        :param formats: formats list
        :param attributes: attributes dictionary (optional)
        """
        if attributes is None:
            attributes = {}
        self.media.append({
            "type": media_type,
            "port": port,
            "protocol": protocol,
            "formats": formats,
            "attributes": attributes
        })

