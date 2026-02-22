import requests
import streamlit as st

st.set_page_config(page_title="AI Chat Assistant", layout="wide")

# Constants - "backend" matches the service name in a docker-compose setup
BACKEND_URL = "http://backend:8080/query"

st.title("💬 Chat Assistant")

# Sidebar for file uploads
with st.sidebar:
    st.header("Documents")
    uploaded_file = st.file_uploader(
        "Upload a document to reference", type=["pdf", "txt", "docx"]
    )
    if uploaded_file:
        st.success(f"Loaded: {uploaded_file.name}")

# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat messages from history on app rerun
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


def stream_backend_response(query):
    """Sends a request to the backend and yields chunks for Streamlit."""
    payload = {"query": query}

    # Optional: logic to handle uploaded file would go here
    # (e.g., sending file metadata or content to the backend)

    try:
        with requests.post(BACKEND_URL, json=payload, stream=True) as response:
            response.raise_for_status()
            for chunk in response.iter_lines():
                if chunk:
                    # Decode chunk (assuming simple text or JSON SSE format)
                    decoded_chunk = chunk.decode("utf-8")
                    # If your backend sends 'data: {"text": "..."}', parse it here:
                    yield decoded_chunk + " "
    except Exception as e:
        yield f"Error connecting to backend: {e!s}"


# React to user input
if prompt := st.chat_input("How can I help you today?"):
    # Display user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Display assistant response with streaming
    with st.chat_message("assistant"):
        response_placeholder = st.empty()
        full_response = st.write_stream(stream_backend_response(prompt))

    st.session_state.messages.append({"role": "assistant", "content": full_response})
