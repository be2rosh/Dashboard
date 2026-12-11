import streamlit as st
import bcrypt

def login():
    if st.session_state.get("authenticated"):
        return st.session_state.get("user")
    st.title("RevenueOS")
    st.subheader("Sign in to your workspace")
    st.caption("Use the account provisioned by your administrator.")
    with st.form("login_form"):
        username=st.text_input("Username")
        password=st.text_input("Password",type="password")
        submitted=st.form_submit_button("Sign in",type="primary",use_container_width=True)
    if submitted:
        users=st.secrets.get("users",{})
        record=users.get(username)
        if record:
            stored=record.get("password_hash","")
            try:
                valid=bcrypt.checkpw(password.encode(),stored.encode())
            except Exception:
                valid=False
            if valid:
                user={"username":username,"name":record.get("name",username),"role":record.get("role","Sales")}
                st.session_state["authenticated"]=True
                st.session_state["user"]=user
                st.rerun()
        st.error("Invalid username or password.")
    st.info("Administrator: configure users and bcrypt password hashes in Streamlit secrets before deployment.")
    return None
