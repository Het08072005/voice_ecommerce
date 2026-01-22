import os
import certifi

# Fix for SSL certificate verify failed on Mac
os.environ["SSL_CERT_FILE"] = certifi.where()

import asyncio, time, json
from dotenv import load_dotenv

from livekit import agents
from livekit.agents import (
    AgentServer,
    AgentSession,
    Agent,
    room_io,
    inference,
)

from livekit.plugins import noise_cancellation, bey, deepgram
from tools import search_products, end_conversation
from prompts import AGENT_INSTRUCTION, SESSION_INSTRUCTION

load_dotenv()

server = AgentServer()
USER_SILENCE_TIMEOUT = 90


class Assistant(Agent):
    def __init__(self, tools=None):
        super().__init__(instructions=AGENT_INSTRUCTION, tools=tools or [])
        self.last_user_time = time.time()
        self.session_active = True

        self.user_session = None
        self.user_avatar = None
        self.user_ctx = None

    async def on_user_message(self, message: str):
        self.last_user_time = time.time()
        print("User:", message)

    async def on_tool_result(self, name: str, result):
        if name == "end_conversation" and result == "CONVERSATION_ENDED_SUCCESSFULLY":
            print(f"End tool triggered: {name}")
            await end_session_gracefully(self)


@server.rtc_session()
async def my_agent(ctx: agents.JobContext):

    stt = inference.STT(model="deepgram/flux-general", language="en")
    tts = deepgram.TTS(model="aura-asteria-en")

    session = AgentSession(
        stt=stt,
        llm="google/gemini-3-flash-preview",
        tts=tts,
    )

    avatar = bey.AvatarSession(
        api_key=os.getenv("BEY_API_KEY"),
        avatar_id=os.getenv("BEY_AVATAR_ID"),
    )

    assistant = Assistant(tools=[search_products, end_conversation])
    assistant.user_session = session
    assistant.user_avatar = avatar
    assistant.user_ctx = ctx

    # Silence watchdog
    asyncio.create_task(silence_monitor(assistant))

    await avatar.start(session, ctx.room)

    await session.start(
        room=ctx.room,
        agent=assistant,
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(
                noise_cancellation=lambda _: noise_cancellation.BVC()
            )
        ),
    )

    await session.generate_reply(instructions=SESSION_INSTRUCTION)


async def silence_monitor(agent: Assistant):
    while agent.session_active:
        await asyncio.sleep(5)
        if time.time() - agent.last_user_time > USER_SILENCE_TIMEOUT:
            print("Silence timeout reached")
            await end_session_gracefully(agent, silent=True)
            break


async def end_session_gracefully(agent: Assistant, silent=False):
    if not agent.session_active:
        return

    agent.session_active = False

    session = agent.user_session
    avatar = agent.user_avatar
    ctx = agent.user_ctx

    try:
        if silent:
            print("Ending session due to silence...")
            await session.generate_reply(
                instructions="It seems you've stepped away. Closing the session now. Goodbye!"
            )
            await asyncio.sleep(3) # Allow TTS to finish
        else:
            print("Ending session gracefully...")

        # 🔔 Final frontend signal (safety)
        # Using reliable=True to ensure the client receives it before disconnection
        print("Sending end_conversation packet to frontend...")
        payload = json.dumps({"type": "end_conversation"})
        await ctx.room.local_participant.publish_data(
            payload.encode("utf-8"),
            reliable=True,
        )
        print("Packet sent.")
        
    except Exception as e:
        print(f"Error during graceful shutdown setup: {e}")

    # Give a brief moment for the packet to actually leave the transport
    await asyncio.sleep(1.0)

    try:
        print("Disconnecting...")
        if avatar:
            await avatar.stop()
        if ctx.room:
            await ctx.room.disconnect()
        print("Disconnected successfully.")
    except Exception as e:
        print("Cleanup disconnect error:", e)


if __name__ == "__main__":
    agents.cli.run_app(server)
