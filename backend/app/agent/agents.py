# import os, asyncio, time, json
# from dotenv import load_dotenv
# from livekit import agents
# from livekit.agents import AgentServer, AgentSession, Agent, room_io, inference
# from livekit.plugins import noise_cancellation, bey, deepgram
# from tools import search_products, end_conversation
# from prompts import AGENT_INSTRUCTION, SESSION_INSTRUCTION

# load_dotenv()
# server = AgentServer()
# USER_SILENCE_TIMEOUT = 90  # Increased for better salesman experience
# END_MARKER = "<<END_CONVERSATION>>"

# class Assistant(Agent):
#     def __init__(self, tools=None):
#         super().__init__(instructions=AGENT_INSTRUCTION, tools=tools if tools else [])
#         self.last_user_time = time.time()
#         self.session_active = True

#     async def on_user_message(self, message: str):
#         self.last_user_time = time.time()
#         print(f"User message: {message}")

# @server.rtc_session()
# async def my_agent(ctx: agents.JobContext):
#     # Initialize session components
#     stt = inference.STT(model="deepgram/flux-general", language="en")
#     llm = "google/gemini-3-flash-preview"
#     tts = deepgram.TTS(model="aura-asteria-en")

#     session = AgentSession(stt=stt, llm=llm, tts=tts)
#     avatar = bey.AvatarSession(api_key=os.getenv("BEY_API_KEY"), avatar_id=os.getenv("BEY_AVATAR_ID"))
    
#     # Create the assistant with tools directly from tools.py
#     assistant = Assistant(tools=[search_products, end_conversation])
#     assistant.user_session = session
#     assistant.user_avatar = avatar
#     assistant.user_ctx = ctx

#     # Helper to handle tool results (e.g. termination marker)
#     async def handle_events():
#         async for event in session.events():
#             if event.type == "tool_call_completed":
#                 # Check for our termination marker returned by the tool
#                 if event.output == "CONVERSATION_ENDED_SUCCESSFULLY":
#                     print("End conversation tool confirmed.")
#                     assistant.session_active = False
#                     await end_session_gracefully(assistant, already_spoken=True)
#                     break
            
#             # Backup: Check for END_MARKER in spoken text
#             if event.type == "agent_response" and END_MARKER in (event.text or ""):
#                 print("End marker detected in response text.")
#                 # We can choose to stay open or end. For now, let's keep it open unless tool is called.

#     # Monitor for silence and tool-triggered exits
#     asyncio.create_task(handle_events())
#     asyncio.create_task(silence_monitor(assistant))

#     # Start the services
#     await avatar.start(session, ctx.room)
#     await session.start(
#         room=ctx.room, 
#         agent=assistant, 
#         room_options=room_io.RoomOptions(
#             audio_input=room_io.AudioInputOptions(
#                 noise_cancellation=lambda _: noise_cancellation.BVC()
#             )
#         )
#     )

#     # Initial salesman greeting
#     await session.generate_reply(instructions=SESSION_INSTRUCTION)

# async def silence_monitor(agent: Assistant):
#     while agent.session_active:
#         await asyncio.sleep(5)
#         if time.time() - agent.last_user_time >= USER_SILENCE_TIMEOUT:
#             print("Silence timeout reached. Closing session.")
#             await end_session_gracefully(agent, silent=True)
#             break

# async def end_session_gracefully(agent: Assistant, silent=False, already_spoken=False):
#     if not agent.session_active:
#         return
#     agent.session_active = False

#     session = agent.user_session
#     avatar = agent.user_avatar
#     ctx = agent.user_ctx

#     if silent:
#         await session.generate_reply(instructions="It seems you've stepped away. I'm closing the session for now. Goodbye!")
#         await asyncio.sleep(3) # Give time to speak
#     elif not already_spoken:
#         await session.generate_reply(instructions="Thanks for visiting! Enjoy your shopping. Goodbye!")
#         await asyncio.sleep(3)

#     # Ensure frontend closes
#     try:
#         payload = json.dumps({"type": "end_conversation"})
#         await ctx.room.local_participant.publish_data(payload.encode("utf-8"), reliable=True)
#     except Exception as e:
#         print(f"Failed to send end packet: {e}")

#     await asyncio.sleep(1)

#     try:
#         await session.stop()
#         await avatar.stop()
#         await ctx.room.disconnect()
#     except Exception as e:
#         print(f"Cleanup error: {e}")

# if __name__ == "__main__":
#     agents.cli.run_app(server)








import os, asyncio, time, json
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

    # ✅ THIS IS THE KEY FIX
    async def on_tool_result(self, name: str, result):
        if name == "end_conversation" and result == "CONVERSATION_ENDED_SUCCESSFULLY":
            print("End tool triggered")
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
            print("Silence timeout")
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
            await session.generate_reply(
                instructions="It seems you've stepped away. Closing the session now. Goodbye!"
            )
            await asyncio.sleep(2)

        # 🔔 Final frontend signal (safety)
        payload = json.dumps({"type": "end_conversation"})
        await ctx.room.local_participant.publish_data(
            payload.encode("utf-8"),
            reliable=True,
        )
    except:
        pass

    await asyncio.sleep(0.5)

    try:
        await session.stop()
        await avatar.stop()
        await ctx.room.disconnect()
    except Exception as e:
        print("Cleanup error:", e)


if __name__ == "__main__":
    agents.cli.run_app(server)
