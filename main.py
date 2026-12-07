from agent import run_agent

def main():
    print("Hi, I'm Golu. Write you query")
    user_input = input("You: ").strip()
    answer = run_agent(user_input)
    print(f"Golu: {answer}")



if __name__ == "__main__":
    main()
