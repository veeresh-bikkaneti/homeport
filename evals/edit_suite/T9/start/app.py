GREETING = "Hello"
NAME = "World"
REPEAT = 1


def main():
    for _ in range(REPEAT):
        print("%s, %s!" % (GREETING, NAME))


if __name__ == "__main__":
    main()
