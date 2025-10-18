import discord
from discord.ext import tasks
import requests
import os
import time

# ==============================================================================
# 봇 설정 및 환경 변수 로드
# 봇 토큰 및 ID는 보안을 위해 'os.environ.get()'을 통해 환경 변수에서 로드됩니다.
# ==============================================================================
# 1. 디스코드 봇 토큰 (필수)
# [보안 수정 완료] 실제 토큰 문자열이 아닌, 환경 변수 이름 "DISCORD_BOT_TOKEN"을 사용합니다.
DISCORD_BOT_TOKEN = os.environ.get("DISCORD_BOT_TOKEN") 

# 2. 유튜브 채널 ID (Project Moon 채널 ID: UCPx0k6-0P1_K_pXw2M4pXJQ)
YOUTUBE_CHANNEL_ID = os.environ.get("YOUTUBE_CHANNEL_ID")
# 3. 디스코드 채널 ID (사용자 채널 ID: 1401348603829817345)
try:
    DISCORD_CHANNEL_ID = int(os.environ.get("DISCORD_CHANNEL_ID", 0))
except ValueError:
    DISCORD_CHANNEL_ID = 0
    print("경고: DISCORD_CHANNEL_ID가 올바른 숫자가 아닙니다. 환경 변수를 확인하세요.")

# 4. 멘션 대상 (사용자 설정: @everyone)
MENTION_TARGET = os.environ.get("MENTION_TARGET", "@everyone")

# 봇 실행 전 필수 검사
if not DISCORD_BOT_TOKEN:
    raise ValueError("DISCORD_BOT_TOKEN 환경 변수가 설정되지 않았습니다. 클라우드 서비스에 토큰을 등록해주세요.")
if not YOUTUBE_CHANNEL_ID:
    raise ValueError("YOUTUBE_CHANNEL_ID 환경 변수가 설정되지 않았습니다. (Project Moon 채널 ID: UCPx0k6-0P1_K_pXw2M4pXJQ)")
if DISCORD_CHANNEL_ID == 0:
    print("경고: DISCORD_CHANNEL_ID 환경 변수가 유효하지 않습니다. (채널 ID: 1401348603829817345)")


# 유튜브 RSS 피드 URL (채널 ID를 기반으로 합니다)
YOUTUBE_RSS_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={YOUTUBE_CHANNEL_ID}"

# 봇의 인텐트 설정
intents = discord.Intents.default()
intents.messages = True
intents.message_content = True 
client = discord.Client(intents=intents)

# 마지막으로 확인된 영상 ID를 파일에 저장하여 봇이 재시작되어도 상태를 유지합니다.
LAST_VIDEO_ID = None
LAST_VIDEO_FILE = "last_video_id.txt"

# ==============================================================================
# 영구 저장 및 로드 함수
# ==============================================================================

def load_last_video_id():
    """파일에서 마지막 영상 ID를 불러옵니다."""
    try:
        if os.path.exists(LAST_VIDEO_FILE):
            with open(LAST_VIDEO_FILE, 'r') as f:
                return f.read().strip()
    except Exception as e:
        print(f"ID 로드 중 오류 발생: {e}")
    return None

def save_last_video_id(video_id):
    """마지막 영상 ID를 파일에 저장합니다."""
    try:
        with open(LAST_VIDEO_FILE, 'w') as f:
            f.write(video_id)
    except Exception as e:
        print(f"ID 저장 중 오류 발생: {e}")

# ==============================================================================
# YouTube 확인 로직
# ==============================================================================
async def get_latest_youtube_video(rss_url):
    """YouTube RSS 피드를 파싱하여 최신 영상 정보를 가져옵니다."""
    try:
        # User-Agent를 설정하여 403 Forbidden 오류를 방지합니다.
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        response = requests.get(rss_url, headers=headers, timeout=10)
        if response.status_code != 200:
            print(f"RSS 요청 실패, 상태 코드: {response.status_code}")
            return None, None

        content = response.text
        
        # XML에서 첫 번째 videoId와 title을 찾습니다.
        video_id_tag_start = content.find("<yt:videoId>")
        if video_id_tag_start == -1: return None, None
        video_id_start = video_id_tag_start + len("<yt:videoId>")
        video_id_end = content.find("</yt:videoId>", video_id_start)
        video_id = content[video_id_start:video_id_end].strip()

        title_tag_start = content.find("<title>")
        if title_tag_start == -1: title = "새 영상"
        else:
            title_start = title_tag_start + len("<title>")
            title_end = content.find("</title>", title_start)
            # HTML 엔티티를 디코딩하고 불필요한 공백을 제거합니다.
            title = content[title_start:title_end].strip().replace("&amp;", "&").replace("<![CDATA[", "").replace("]]>", "")

        return video_id, title

    except Exception as e:
        print(f"YouTube RSS 확인 중 오류 발생: {e}")
        return None, None

@tasks.loop(minutes=5.0)  # 5분마다 확인
async def check_youtube_feed():
    """유튜브 피드를 확인하고 새 영상이 있으면 Discord에 알립니다."""
    global LAST_VIDEO_ID
    
    if not client.is_ready():
        return

    latest_video_id, latest_video_title = await get_latest_youtube_video(YOUTUBE_RSS_URL)

    if latest_video_id is None:
        return

    # 1. 봇 시작 시 초기화: 영구 저장된 ID를 불러오거나, 없으면 현재 최신 ID로 초기 설정합니다.
    if LAST_VIDEO_ID is None:
        LAST_VIDEO_ID = load_last_video_id()
        if LAST_VIDEO_ID is None:
             LAST_VIDEO_ID = latest_video_id
             save_last_video_id(LAST_VIDEO_ID)
             print(f"봇 초기화: 마지막 영상 ID를 {LAST_VIDEO_ID}로 설정했습니다.")
             return

    # 2. 새 영상 확인 및 알림
    if latest_video_id != LAST_VIDEO_ID:
        print(f"새 영상 발견! 이전 ID: {LAST_VIDEO_ID}, 새 ID: {latest_video_id}")
        
        video_link = f"https://www.youtube.com/watch?v={latest_video_id}"
        channel = client.get_channel(DISCORD_CHANNEL_ID)
        
        if channel:
            # 임베드 메시지 생성
            embed = discord.Embed(
                title=f"📺 새 영상 업로드: {latest_video_title}",
                url=video_link,
                color=0xFF0000 
            )
            # 유튜브 썸네일을 사용하여 시각적인 효과를 높입니다.
            embed.set_thumbnail(url=f"https://i.ytimg.com/vi/{latest_video_id}/hqdefault.jpg") 
            embed.add_field(name="채널 바로가기", value=f"[영상 링크]({video_link})", inline=False)
            embed.set_footer(text=f"업로드 시간: {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(time.time()))} UTC")

            try:
                await channel.send(
                    content=f"{MENTION_TARGET} ✨ [Project Moon] 채널에 새 영상이 올라왔습니다!",
                    embed=embed
                )
            except Exception as e:
                print(f"Discord 메시지 전송 중 오류 발생: {e}")
        else:
            print(f"Discord 채널 ID ({DISCORD_CHANNEL_ID})를 찾을 수 없습니다. (ID 복사 오류일 수 있음)")

        # ID 업데이트 및 영구 저장
        LAST_VIDEO_ID = latest_video_id
        save_last_video_id(LAST_VIDEO_ID)
        
# ==============================================================================
# Discord 이벤트 핸들러 및 봇 실행
# ==============================================================================
@client.event
async def on_ready():
    """봇이 Discord에 성공적으로 연결되었을 때 실행됩니다."""
    print(f"봇 연결 성공! 사용자: {client.user.name}")
    if not check_youtube_feed.is_running():
        check_youtube_feed.start()
        print("YouTube 피드 확인 작업이 시작되었습니다 (5분 주기).")

if __name__ == "__main__":
    try:
        client.run(DISCORD_BOT_TOKEN)
    except discord.errors.LoginFailure:
        print("오류: 잘못된 봇 토큰이 입력되었습니다. 'DISCORD_BOT_TOKEN' 환경 변수를 확인해주세요.")
    except Exception as e:
        print(f"봇 실행 중 예상치 못한 오류 발생: {e}")
