# file: speech_service.py

import os
import asyncio
import azure.cognitiveservices.speech as speechsdk

# --- AZURE CLIENTS SETUP ---
# In a real app, these would come from your config/environment
SPEECH_KEY = os.getenv("SPEECH_KEY", "your_speech_key")
SPEECH_REGION = os.getenv("SPEECH_REGION", "your_speech_region")


async def transcribe_stream_with_callbacks(audio_bytes: bytes, recognizing_cb, recognized_cb):
    """
    Performs continuous speech recognition on audio bytes and triggers
    callbacks for intermediate and final results.
    
    Args:
        audio_bytes: The raw bytes of the audio file.
        recognizing_cb: An async function to call with intermediate results.
        recognized_cb: A sync function to call with final utterance results.
    """
    speech_config = speechsdk.SpeechConfig(subscription=SPEECH_KEY, region=SPEECH_REGION)
    stream = speechsdk.audio.PushAudioInputStream()
    audio_config = speechsdk.audio.AudioConfig(stream=stream)
    recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)

    # This event signals the end of the transcription session
    done = asyncio.Event()

    # Connect the provided callbacks to the recognizer's events
    recognizer.recognizing.connect(recognizing_cb)
    recognizer.recognized.connect(recognized_cb)
    recognizer.session_stopped.connect(lambda evt: done.set())
    recognizer.canceled.connect(lambda evt: done.set())

    # Start the recognition in the background
    recognizer.start_continuous_recognition()
    
    # Push the audio data into the stream and close it
    stream.write(audio_bytes)
    stream.close()

    # Wait until the session is stopped (transcription is complete)
    await done.wait()

    # Clean up the recognizer
    recognizer.stop_continuous_recognition()