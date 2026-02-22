from tools.document_qa.parser import parse_document

if __name__ == "__main__":
    document = parse_document("frontend/test.pdf")
    print(document.pages[0].tables[0])
