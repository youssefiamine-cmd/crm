from markdown_pdf import MarkdownPdf, Section

def convert():
    pdf = MarkdownPdf(toc_level=2)
    with open('docs/MANUEL_ADMINISTRATEUR_CRM_JALTEST.md', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # We'll just add the whole content as one section
    pdf.add_section(Section(content))
    pdf.save('docs/MANUEL_ADMINISTRATEUR_CRM_JALTEST.pdf')
    print("PDF generated successfully.")

if __name__ == '__main__':
    convert()
