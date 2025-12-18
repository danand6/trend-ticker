"""
Custom TrendReq that injects browser headers to reduce Google Trends 429s.

Paste the headers you copied from Chrome DevTools (Copy as cURL -> curlconverter.com) into the
HEADERS dict below. Do NOT commit real cookies/headers to version control.
"""
from __future__ import annotations

from pytrends.request import TrendReq as BaseTrendReq

# Replace the placeholder below with the dict produced by curlconverter.com
# Example structure (do not leave None values):
# HEADERS = {
#     "accept": "...",
#     "accept-language": "...",
#     "cookie": "...",
#     "user-agent": "...",
#     ...
# }
#HEADERS = {}
HEADERS = {
    'accept': 'application/json, text/plain, */*',
    'accept-language': 'en-US,en;q=0.9',
    'content-type': 'application/json;charset=UTF-8',
    'origin': 'https://trends.google.com',
    'priority': 'u=1, i',
    'referer': 'https://trends.google.com/trends/explore?date=today%201-m&geo=US&q=wardrobe%20management&hl=en',
    'sec-ch-ua': '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
    'sec-ch-ua-arch': '"arm"',
    'sec-ch-ua-bitness': '"64"',
    'sec-ch-ua-form-factors': '"Desktop"',
    'sec-ch-ua-full-version': '"142.0.7444.177"',
    'sec-ch-ua-full-version-list': '"Chromium";v="142.0.7444.177", "Google Chrome";v="142.0.7444.177", "Not_A Brand";v="99.0.0.0"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-model': '""',
    'sec-ch-ua-platform': '"macOS"',
    'sec-ch-ua-platform-version': '"26.1.0"',
    'sec-ch-ua-wow64': '?0',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
    'x-browser-channel': 'stable',
    'x-browser-copyright': 'Copyright 2025 Google LLC. All Rights reserved.',
    'x-browser-validation': 'd//u4R5DiWup/ApEN0L4er68I4A=',
    'x-browser-year': '2025',
    'x-client-data': 'CIm2yQEIprbJAQipncoBCPSNywEIkqHLAQiGoM0BCJaMzwEIvZHPAQjrmM8BCKOazwEI1prPAQj+m88BCMSezwEY7IXPARiyhs8BGMSWzwEYwqHPAQ==',
    'cookie': '__utma=10102256.77129333.1764965966.1764966241.1765827531.2; __utmc=10102256; __utmz=10102256.1765827531.2.2.utmcsr=trends.google.com|utmccn=(referral)|utmcmd=referral|utmcct=/; __utmt=1; __utmb=10102256.4.9.1765827533885; OTZ=8377699_88_88_104280_84_446940; SID=g.a0004QgW9cPA4IwpzyBUFwWZW5e4g_MJUfM7x3BNPP9VVQKDad90JjstQSB15DTstDnu1k7LgQACgYKARASARQSFQHGX2Mi74BbvOCdFF4Kve5cK5xGFhoVAUF8yKq9OP48Q0UX1GLuOTEYYLOY0076; __Secure-1PSID=g.a0004QgW9cPA4IwpzyBUFwWZW5e4g_MJUfM7x3BNPP9VVQKDad90Kkoy2Bq9smxQUZkhBt-lkQACgYKAVoSARQSFQHGX2MiSjEHm5OYV2DZEkrwcT7-KhoVAUF8yKqsYtWpo5w1-8jADGb3rNd60076; __Secure-3PSID=g.a0004QgW9cPA4IwpzyBUFwWZW5e4g_MJUfM7x3BNPP9VVQKDad90cjYVA_-gqLb7ZUCuhOKY5AACgYKAcgSARQSFQHGX2MiRvocRe0LWhugRj48fiwsyhoVAUF8yKoh7A_lSvCOmbIjUMv0c2xC0076; HSID=A62spQI1DtCHQoYpI; SSID=AMzsTub-tZEsOfEt1; APISID=S4CeQ70u2h3zzt4u/A7ZtLno3fdiOzy8cK; SAPISID=7784134W0F4RhaAp/AKum9NFzPwc1fFdH2; __Secure-1PAPISID=7784134W0F4RhaAp/AKum9NFzPwc1fFdH2; __Secure-3PAPISID=7784134W0F4RhaAp/AKum9NFzPwc1fFdH2; __Secure-BUCKET=CK8B; AEC=AaJma5uDb0IR-tznvDOIqiEb8V4AMSQ7-lDZeLE9I99ERAisxH_d7JMyWl0; __Secure-1PSIDTS=sidts-CjEBflaCdSjb17hjHI9FeGtGn4LAGXBdyRLNSSQRxP1gf48WmXTfixKJXeYO6e5zlKq-EAA; __Secure-3PSIDTS=sidts-CjEBflaCdSjb17hjHI9FeGtGn4LAGXBdyRLNSSQRxP1gf48WmXTfixKJXeYO6e5zlKq-EAA; NID=527=xU_ujQzF-FIFZf9zbMaYOF7iktdDOsbCtNanRZUu51OGS_4w9Az-O6HYI1a2FFoUk6FZ82tSjjeIB0QbXhxTTacrEILIG2UvbOaZo9s_CPIseMF6k6CUeECebL_9m08Y9gsMoJI3VnamfyoAobHe1k_S-fDVlAoipTVzNHx5dqKwX77L5KkZjeX55ahWnjAK2vppVoXkJfKCgxilWIRm3ab7iA17L2CBnW6amDocaZsw0-Il1Qu7NcGMFXWrSKDf7E3egNSUHPmc56I-uKJZH5p2WhOQU1FpOSsoH2FtyVLajbtH2SxSsk13q1AMXWM0tva9Jb9z9t2FOBqK4LXFd2M2K2uOulg2RadDH-tHTz6jNVV236xp; _gid=GA1.3.747946878.1765827525; _gat_gtag_UA_4401283=1; _ga=GA1.3.77129333.1764965966; SIDCC=AKEyXzXOZnCayi8NzH-1StqMPPjzkZB3KCPAZ9wdxtKaipLkagzVI6OEJ5tATNhnrefd4NbqRZs; __Secure-1PSIDCC=AKEyXzXtyDywHZbYAG6JtfrhdifWMHbESUV9ZOuKbgmRshUi40bUqg15Z4tS6o2jnVXqrG2xNh8; __Secure-3PSIDCC=AKEyXzW0q_yJXvo_gjGhBXEqJKfFbLuDbyJS0OvzrFZBA3qnPxhGYLNOnQGhn-SkT4-1Hfgu8yxS; _ga_VWZPXDNJJB=GS2.1.s1765827524$o3$g1$t1765827554$j31$l0$h0',
}

class TrendReq(BaseTrendReq):
    def _get_data(self, url, method="get", trim_chars=0, **kwargs):
        if not HEADERS:
            # Fall back to default behavior if headers are not provided.
            return super()._get_data(url, method=method, trim_chars=trim_chars, **kwargs)

        return super()._get_data(
            url,
            method=method,
            trim_chars=trim_chars,
            headers=HEADERS,
            **kwargs,
        )
