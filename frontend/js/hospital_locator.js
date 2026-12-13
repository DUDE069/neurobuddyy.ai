/**
 * NeuroBuddyy.AI — Modular Hospital Locator & Interactive District/OSM Fallback
 * Handles India state/district/area selection (plus custom district/town),
 * /api/save-user-location resolution with live OSM / Google Maps fallback notices,
 * and saved hospital card rendering.
 */
(function (global) {
  function esc(str) {
    if (typeof global.sanitizeHTML === 'function') return global.sanitizeHTML(str);
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeHttpUrl(url) {
    if (typeof global.nbSanitizeHttpUrl === 'function') return global.nbSanitizeHttpUrl(url);
    const s = String(url || '').trim();
    return /^https?:\/\//i.test(s) ? s : '#';
  }

  function getApiBase() {
    return (typeof global.BACKEND_URL === 'string') ? global.BACKEND_URL : '';
  }

  async function getHeaders(extra) {
    if (typeof global.nbGetAuthHeaders === 'function') {
      return global.nbGetAuthHeaders(extra || {});
    }
    return extra || {};
  }

  const districtData = {
    "Andaman & Nicobar Islands": ["Nicobar","North & Middle Andaman","South Andaman"],
    "Andhra Pradesh": ["Anantapur","Chittoor","East Godavari","Guntur","Kadapa","Krishna","Kurnool","Nellore","Prakasam","Srikakulam","Visakhapatnam","Vizianagaram","West Godavari"],
    "Arunachal Pradesh": ["Anjaw","Changlang","East Kameng","East Siang","Kurung Kumey","Lohit","Lower Dibang Valley","Lower Siang","Lower Subansiri","Namsai","Papum Pare","Shi Yomi","Siang","Tawang","Tirap","Upper Dibang Valley","Upper Siang","Upper Subansiri","West Kameng","West Siang"],
    "Assam": ["Baksa","Barpeta","Biswanath","Bongaigaon","Cachar","Charaideo","Chirang","Darrang","Dhemaji","Dhubri","Dibrugarh","Dima Hasao","Guwahati","Goalpara","Golaghat","Hailakandi","Hojai","Jorhat","Kamrup","Kamrup Metropolitan","Karbi Anglong","Karimganj","Kokrajhar","Lakhimpur","Majuli","Morigaon","Nagaon","Nalbari","Sivasagar","Sonitpur","Tinsukia","Udalguri","West Karbi Anglong"],
    "Bihar": ["Araria","Arwal","Aurangabad","Banka","Begusarai","Bhagalpur","Bhojpur","Buxar","Darbhanga","East Champaran","Gaya","Gopalganj","Jamui","Jehanabad","Kaimur","Katihar","Khagaria","Kishanganj","Lakhisarai","Madhepura","Madhubani","Munger","Muzaffarpur","Nalanda","Nawada","Pashchim Champaran","Patna","Purba Champaran","Purnia","Rohtas","Saharsa","Samastipur","Saran","Sheikhpura","Sheohar","Sitamarhi","Siwan","Supaul","Vaishali","West Champaran"],
    "Chandigarh": ["Chandigarh"],
    "Chhattisgarh": ["Balod","Baloda Bazar","Balrampur","Bastar","Bemetara","Bijapur","Bilaspur","Dakshin Bastar (Dantewada)","Dhamtari","Durg","Gariaband","Janjgir-Champa","Jashpur","Kabirdham","Kanker","Kondagaon","Korba","Koriya","Mahasamund","Mungeli","Narayanpur","Raigarh","Raipur","Rajnandgaon","Sukma","Surajpur","Surguja"],
    "Dadra & Nagar Haveli and Daman & Diu": ["Dadra & Nagar Haveli","Daman","Diu"],
    "Delhi": ["Central Delhi","East Delhi","New Delhi","North Delhi","North East Delhi","North West Delhi","Shahdara","South Delhi","South East Delhi","South West Delhi","West Delhi"],
    "Goa": ["North Goa","South Goa"],
    "Gujarat": ["Ahmedabad","Amreli","Anand","Aravalli","Banaskantha","Bharuch","Bhavnagar","Botad","Chhota Udaipur","Dahod","Dang","Devbhoomi Dwarka","Gandhinagar","Gir Somnath","Jamnagar","Junagadh","Kheda","Kutch","Mahisagar","Mehsana","Morbi","Narmada","Navsari","Panchmahal","Patan","Porbandar","Rajkot","Sabarkantha","Surat","Surendranagar","Tapi","Vadodara","Valsad"],
    "Haryana": ["Ambala","Bhiwani","Charkhi Dadri","Faridabad","Fatehabad","Gurugram","Hisar","Jhajjar","Jind","Kaithal","Kurukshetra","Mahendragarh","Nuh","Palwal","Panchkula","Panipat","Rewari","Rohtak","Sirsa","Sonipat","Yamunanagar"],
    "Himachal Pradesh": ["Bilaspur","Chamba","Hamirpur","Kangra","Kinnaur","Kullu","Lahaul & Spiti","Mandi","Shimla","Sirmaur","Solan","Una"],
    "Jammu & Kashmir": ["Anantnag","Bandipora","Baramulla","Budgam","Doda","Ganderbal","Kulgam","Kupwara","Kishtwar","Poonch","Pulwama","Ramban","Reasi","Samba","Shopian","Srinagar","Udhampur","Rajouri","Kathua"],
    "Jharkhand": ["Bokaro","Chatra","Deoghar","Dhanbad","Dumka","East Singhbhum","Garhwa","Giridih","Godda","Gumla","Hazaribagh","Jamtara","Khunti","Koderma","Latehar","Lohardaga","Pakur","Palamu","Ramgarh","Ranchi","Sahibganj","Seraikela Kharsawan","Simdega","West Singhbhum"],
    "Karnataka": ["Bagalkot","Ballari","Belagavi","Bengaluru Rural","Bengaluru Urban","Bidar","Chamarajanagar","Chikkaballapura","Chikkamagaluru","Chitradurga","Dakshina Kannada","Davanagere","Dharwad","Gadag","Hassan","Haveri","Kalaburagi","Kodagu","Kolar","Mandya","Mysuru","Raichur","Ramanagara","Shivamogga","Tumakuru","Udupi","Uttara Kannada","Vijayapura","Yadgir"],
    "Kerala": ["Alappuzha","Ernakulam","Idukki","Kannur","Kasaragod","Kollam","Kottayam","Kozhikode","Malappuram","Palakkad","Pathanamthitta","Thiruvananthapuram","Thrissur","Wayanad"],
    "Lakshadweep": ["Lakshadweep"],
    "Madhya Pradesh": ["Agar Malwa","Alirajpur","Anuppur","Ashoknagar","Balaghat","Barwani","Betul","Bhind","Bhopal","Burhanpur","Chhatarpur","Chhindwara","Damoh","Datia","Dewas","Dhar","Dindori","Guna","Gwalior","Harda","Hoshangabad","Indore","Jabalpur","Jhabua","Katni","Khandwa","Khargone","Mandla","Mandsaur","Morena","Narsinghpur","Neemuch","Panna","Rajgarh","Ratlam","Rewa","Sagar","Satna","Sehore","Seoni","Shahdol","Shajapur","Sheopur","Shivpuri","Singrauli","Tikamgarh","Ujjain"],
    "Maharashtra": ["Ahmednagar","Akola","Amravati","Aurangabad","Beed","Bhandara","Buldhana","Chandrapur","Dhule","Gadchiroli","Gondia","Hingoli","Jalgaon","Jalna","Kolhapur","Latur","Mumbai City","Mumbai Suburban","Nagpur","Nanded","Nandurbar","Nashik","Osmanabad","Palghar","Parbhani","Pune","Raigad","Ratnagiri","Sangli","Satara","Sindhudurg","Solapur","Thane","Wardha","Washim","Yavatmal"],
    "Manipur": ["Bishnupur","Chandel","Churachandpur","Imphal East","Imphal West","Jiribam","Kakching","Kamjong","Kangpokpi","Noney","Pherzawl","Senapati","Tamenglong","Tengnoupal","Thoubal","Ukhrul"],
    "Meghalaya": ["East Garo Hills","East Jaintia Hills","East Khasi Hills","North Garo Hills","Ri Bhoi","South Garo Hills","South West Garo Hills","West Garo Hills","West Jaintia Hills","West Khasi Hills"],
    "Mizoram": ["Aizawl","Champhai","Hnahthial","Khawzawl","Kolasib","Lawngtlai","Lunglei","Mamit","Siaha","Serchhip"],
    "Nagaland": ["Dimapur","Kiphire","Kohima","Longleng","Mokokchung","Mon","Niuland","Noklak","Peren","Phek","Tuensang","Wokha","Zünheboto"],
    "Odisha": ["Angul","Balangir","Balasore","Bargarh","Bhadrak","Boudh","Cuttack","Deogarh","Dhenkanal","Gajapati","Ganjam","Jagatsinghpur","Jajpur","Jharsuguda","Kalahandi","Kandhamal","Kendrapara","Kendujhar","Khordha","Koraput","Malkangiri","Mayurbhanj","Nabarangpur","Nayagarh","Nuapada","Puri","Rayagada","Sambalpur","Sonepur","Sundergarh"],
    "Puducherry": ["Karaikal","Mahe","Puducherry","Yanam"],
    "Punjab": ["Amritsar","Barnala","Bathinda","Faridkot","Fatehgarh Sahib","Fazilka","Firozpur","Gurdaspur","Hoshiarpur","Jalandhar","Kapurthala","Ludhiana","Mansa","Moga","Pathankot","Patiala","Rupnagar","Sahibzada Ajit Singh Nagar (Mohali)","Sangrur","Tarn Taran"],
    "Rajasthan": ["Ajmer","Alwar","Banswara","Baran","Barmer","Bharatpur","Bhilwara","Bikaner","Bundi","Chittorgarh","Churu","Dausa","Dholpur","Dungarpur","Hanumangarh","Jaipur","Jaisalmer","Jalore","Jhalawar","Jhunjhunu","Jodhpur","Karauli","Kota","Nagaur","Pali","Pratapgarh","Rajsamand","Sawai Madhopur","Sikar","Sirohi","Sri Ganganagar","Tonk","Udaipur"],
    "Sikkim": ["East Sikkim","North Sikkim","South Sikkim","West Sikkim"],
    "Tamil Nadu": ["Ariyalur","Chengalpattu","Chennai","Coimbatore","Cuddalore","Dharmapuri","Dindigul","Erode","Kallakurichi","Kanchipuram","Kanyakumari","Karur","Krishnagiri","Madurai","Nagapattinam","Namakkal","Nilgiris","Perambalur","Pudukkottai","Ramanathapuram","Ranipet","Salem","Sivaganga","Tenkasi","Thanjavur","Theni","Thoothukudi","Tiruchirappalli","Tirunelveli","Tirupathur","Tiruppur","Tiruvallur","Tiruvannamalai","Tiruvarur","Vellore","Viluppuram","Virudhunagar"],
    "Telangana": ["Adilabad","Bhadradri Kothagudem","Hyderabad","Jagtial","Jangaon","Jayashankar Bhupalpally","Jogulamba Gadwal","Kamareddy","Karimnagar","Khammam","Kumuram Bheem Asifabad","Mahabubabad","Mahabubnagar","Mancherial","Medak","Medchal-Malkajgiri","Mulugu","Nagarkurnool","Nalgonda","Narayanpet","Nizamabad","Peddapalli","Rajanna Sircilla","Ranga Reddy","Sangareddy","Siddipet","Suryapet","Vikarabad","Wanaparthy","Warangal (Urban)","Warangal (Rural)","Yadadri Bhuvanagiri"],
    "Tripura": ["Dhalai","Gomati","Khowai","North Tripura","Sepahijala","South Tripura","Unakoti","West Tripura"],
    "Uttarakhand": ["Almora","Bageshwar","Chamoli","Champawat","Dehradun","Haridwar","Nainital","Pauri Garhwal","Pithoragarh","Rudraprayag","Tehri Garhwal","Udham Singh Nagar","Uttarkashi"],
    "Uttar Pradesh": ["Agra","Aligarh","Ambedkar Nagar","Amethi","Amroha","Auraiya","Ayodhya","Azamgarh","Baghpat","Bahraich","Ballia","Banda","Barabanki","Bareilly","Basti","Bijnor","Bulandshahr","Chandauli","Chitrakoot","Deoria","Etah","Etawah","Farrukhabad","Fatehpur","Firozabad","Gautam Buddha Nagar","Ghaziabad","Ghazipur","Hardoi","Hathras","Jalaun","Jaunpur","Jhansi","Kannauj","Kanpur Dehat","Kanpur Nagar","Kasganj","Kaushambi","Kushinagar","Lalitpur","Lucknow","Maharajganj","Mahoba","Mainpuri","Mathura","Mau","Meerut","Mirzapur","Moradabad","Muzaffarnagar","Pilibhit","Pratapgarh","Rae Bareli","Rampur","Saharanpur","Sambhal","Sant Kabir Nagar","Shahjahanpur","Shamli","Shravasti","Siddharthnagar","Sitapur","Sonbhadra","Sultanpur","Unnao","Varanasi"],
    "West Bengal": ["Alipurduar","Bankura","Birbhum","Cooch Behar","Dakshin Dinajpur","Darjeeling","Hooghly","Howrah","Jalpaiguri","Jhargram","Kalimpong","Kolkata","Malda","Murshidabad","Nadia","North 24 Parganas","Paschim Medinipur","Purba Medinipur","Purulia","South 24 Parganas","Uttar Dinajpur"]
  };

  const areaData = {
    "Central Delhi": ["Connaught Place", "Karol Bagh", "Paharganj", "Rajinder Nagar", "Patel Nagar"],
    "South Delhi": ["Hauz Khas", "Saket", "Greater Kailash", "Lajpat Nagar", "Nehru Place", "Defence Colony"],
    "West Delhi": ["Rajouri Garden", "Janakpuri", "Punjabi Bagh", "Vikaspuri", "Tilak Nagar"],
    "New Delhi": ["Lodhi Road", "Chanakyapuri", "RK Puram", "Khan Market", "Vasant Vihar"],
    "North Delhi": ["Civil Lines", "Kamla Nagar", "Model Town", "Kashmere Gate", "Shakti Nagar"],
    "East Delhi": ["Preet Vihar", "Laxmi Nagar", "Mayur Vihar", "Gandhi Nagar", "Krishna Nagar"],
    "North East Delhi": ["Seelampur", "Shahdara", "Dilshad Garden", "Nand Nagri", "Yamuna Vihar"],
    "North West Delhi": ["Rohini", "Pitampura", "Shalimar Bagh", "Model Town", "Saraswati Vihar"],
    "South East Delhi": ["Kalkaji", "Okhla", "Jamia Nagar", "Govindpuri", "Sarita Vihar"],
    "South West Delhi": ["Dwarka", "Vasant Kunj", "Najafgarh", "Uttam Nagar", "Kapashera"],
    "Shahdara": ["Dilshad Garden", "Karkardooma", "Vivek Vihar", "Jhilmil", "Nand Nagri"],
    "Mumbai City": ["Colaba", "Fort", "Marine Drive", "Churchgate", "Nariman Point", "Girgaon"],
    "Mumbai Suburban": ["Andheri", "Bandra", "Borivali", "Dadar", "Kurla", "Mulund", "Goregaon"],
    "Bengaluru Urban": ["Koramangala", "Whitefield", "Indiranagar", "Jayanagar", "Electronic City", "BTM Layout"],
    "Bengaluru Rural": ["Nelamangala", "Doddaballapura", "Devanahalli", "Hosakote"],
    "Chennai": ["T Nagar", "Anna Nagar", "Velachery", "Adyar", "Mylapore", "Egmore", "Nungambakkam"],
    "Kolkata": ["Salt Lake", "Park Street", "Ballygunge", "Alipore", "New Town", "Behala", "Tollygunge"],
    "Howrah": ["Shibpur", "Liluah", "Bally", "Santragachi", "Howrah Maidan"],
    "Hyderabad": ["Banjara Hills", "Jubilee Hills", "HITEC City", "Gachibowli", "Madhapur", "Secunderabad"],
    "Pune": ["Koregaon Park", "Shivaji Nagar", "Kothrud", "Hinjewadi", "Viman Nagar", "Aundh", "Deccan"],
    "Ahmedabad": ["Satellite", "Vastrapur", "CG Road", "Maninagar", "Navrangpura", "Bopal"],
    "Jaipur": ["Malviya Nagar", "C-Scheme", "MI Road", "Vaishali Nagar", "Mansarovar", "Raja Park"],
    "Lucknow": ["Hazratganj", "Gomti Nagar", "Alambagh", "Aliganj", "Indira Nagar", "Mahanagar"],
    "Kanpur Nagar": ["Civil Lines", "Swaroop Nagar", "Kakadeo", "Panki", "GTB Nagar"],
    "Nagpur": ["Sitabuldi", "Dharampeth", "Sadar", "Civil Lines", "Khamla", "Wardha Road"],
    "Indore": ["Vijay Nagar", "Palasia", "MG Road", "Rau", "Sanwer Road", "AB Road"],
    "Bhopal": ["New Market", "MP Nagar", "Arera Colony", "Kolar", "Berasia Road"],
    "Patna": ["Boring Road", "Fraser Road", "Kankarbagh", "Rajendra Nagar", "Patliputra", "Gandhi Maidan"],
    "Surat": ["Adajan", "Vesu", "Piplod", "Athwa", "Katargam", "Rander"],
    "Visakhapatnam": ["MVP Colony", "Dwaraka Nagar", "Gajuwaka", "Madhurawada", "Rushikonda"],
    "Vadodara": ["Alkapuri", "Sayajigunj", "Fatehgunj", "Manjalpur", "Gotri", "Akota"],
    "Chandigarh": ["Sector 17", "Sector 22", "Sector 35", "Elante Mall", "Sukhna Lake"],
    "Guwahati": ["Fancy Bazar", "Paltan Bazar", "Pan Bazaar", "Ulubari", "Six Mile", "Beltola", "Ganeshguri"],
    "Kamrup Metropolitan": ["Dispur", "Bharalumukh", "Maligaon", "Khanapara", "Basistha"],
    "Goalpara": ["Seven Sister Hospital","Goalpara Railway Station","Near Transport","Pragati-Nagar","Bara Bazar","Lakhipur","Dudhnoi","Matia","Rangjuli","Balijana","Agia","Krishnai","Civil Hospital Goalpara","Goalpara Circuit House","DC Office Road","Goalpara College","Mission Chariali","Kachugaon","Jaleswar","Goalpara Stadium","Old Bus Stand","New Market Area","Goalpara Police Station","Block Development Office","Goalpara Post Office","NH-17 Road","Goalpara Medical College Area"],
    "Coimbatore": ["RS Puram", "Gandhipuram", "Peelamedu", "Saibaba Colony", "Race Course"],
    "Ernakulam": ["Marine Drive", "MG Road", "Kadavanthra", "Kaloor", "Edappally", "Kakkanad"],
    "Thiruvananthapuram": ["Vellayambalam", "Pattom", "Vazhuthacaud", "Sasthamangalam", "Medical College"],
    "Kozhikode": ["SM Street", "Mavoor Road", "West Hill", "Kallai", "Beach Road"],
    "Mysuru": ["Chamundipuram", "Saraswathipuram", "Kuvempunagar", "Vijayanagar", "Yadavagiri"],
    "Madurai": ["Anna Nagar", "KK Nagar", "Sellur", "Villapuram", "Goripalayam"],
    "Agra": ["Sadar Bazaar", "Kamla Nagar", "Sikandra", "Dayal Bagh", "Tajganj", "Sanjay Place"],
    "Varanasi": ["Godowlia", "Lanka", "Sigra", "Bhelupur", "Maidagin", "Lahurabir"],
    "Ranchi": ["Albert Ekka Chowk", "Harmu", "Doranda", "Kanke", "Hinoo", "Lalpur"],
    "Jodhpur": ["Paota", "Sardarpura", "Shastri Nagar", "Ratanada", "Chopasni"],
    "Gwalior": ["Lashkar", "Morar", "City Centre", "Thatipur", "Kampoo"],
    "Gurugram": ["DLF Phase 1", "Sector 14", "MG Road", "Sohna Road", "Golf Course Road", "Cyber City"],
    "Faridabad": ["Sector 15", "NIT", "Old Faridabad", "Sector 21", "Ballabhgarh"],
    "Amritsar": ["Ranjit Avenue", "Mall Road", "Lawrence Road", "Golden Temple", "Majitha Road"],
    "Ludhiana": ["Sarabha Nagar", "Civil Lines", "Model Town", "Dugri", "Ferozepur Road"],
    "Jalandhar": ["Model Town", "Civil Lines", "Cantt Area", "Ladowali Road", "Kapurthala Road"],
    "Dehradun": ["Rajpur Road", "Mussoorie Road", "Sahastradhara Road", "Clock Tower", "Clement Town"],
    "Haridwar": ["Har Ki Pauri", "BHEL", "Jwalapur", "Ranipur", "Kankhal"],
    "Darjeeling": ["Chowrasta", "Mall Road", "Ghoom", "Lebong", "Happy Valley"],
    "Raipur": ["Shankar Nagar", "Civil Lines", "Devendra Nagar", "Pandri", "Telibandha"],
    "Bilaspur": ["Vyapar Vihar", "Nehru Nagar", "Link Road", "Torwa", "Seepat Road"],
    "Jammu": ["Gandhi Nagar", "Bahu Plaza", "Residency Road", "Raghunath Bazar", "Canal Road"],
    "Srinagar": ["Lal Chowk", "Dal Lake", "Residency Road", "Rajbagh", "Jawahar Nagar"],
    "Dibrugarh": ["Graham Bazar", "Mancotta Road", "Chowkidingee", "Lahowal"],
    "Jorhat": ["AT Road", "Gar Ali", "Mithapukhuri", "Tarajan"],
    "Tinsukia": ["Rangagora", "Bordumsa", "Makum", "Panitola"],
    "Silchar": ["Tarapur", "Rangirkhari", "Premtala", "Ambicapatty"],
    "North 24 Parganas": ["Barasat", "Barrackpore", "Dum Dum", "Madhyamgram", "New Town"],
    "South 24 Parganas": ["Sonarpur", "Baruipur", "Diamond Harbour", "Canning"],
    "Warangal (Urban)": ["Kazipet", "Hanamkonda", "Subedari", "Nakkalagutta"],
    "Karimnagar": ["Mankammathota", "Mukarampura", "Bhagathnagar", "Ramnagar"],
    "Guntur": ["Lakshmipuram", "Arundelpet", "Brodipet", "Kothapet"],
    "Vijayawada": ["Benz Circle", "Governorpet", "Patamata", "Auto Nagar"],
    "Kannur": ["Fort Road", "Thalassery", "Payyambalam", "Thana"],
    "Kollam": ["Chinnakada", "Kilikollur", "Asramam", "Sakthikulangara"],
    "Udaipur": ["City Palace", "Lake Pichola", "Fateh Sagar", "Bapu Bazar"],
    "Bikaner": ["Karni Nagar", "Rani Bazar", "Ganganagar Road"],
    "Ajmer": ["Pushkar", "Vaishali Nagar", "Nasirabad", "Beawar"],
    "Jabalpur": ["Napier Town", "Civil Lines", "Russell Chowk", "Vijay Nagar"],
    "Ujjain": ["Freeganj", "Dewas Gate", "Mahakal Temple", "Dhanvantri Nagar"],
    "Allahabad": ["Civil Lines", "Georgetown", "Katra", "Lukerganj"],
    "Meerut": ["Shastri Nagar", "Brahmpuri", "Sadar Bazar", "Pallavpuram"],
    "Bareilly": ["Civil Lines", "Pilibhit Road", "CB Ganj", "Subhash Nagar"],
    "Gaya": ["Town Hall", "Rampur", "Tikari", "Manpur"],
    "Bhagalpur": ["Nathnagar", "Tilkamanjhi", "Sabour", "Kahalgaon"],
    "Muzaffarpur": ["Juran Chhapra", "Motipur", "Brahampur"],
    "North Goa": ["Panaji", "Mapusa", "Candolim", "Calangute", "Baga", "Anjuna"],
    "South Goa": ["Margao", "Colva", "Benaulim", "Palolem", "Vasco da Gama"],
    "Dhanbad": ["Bank More", "Hirapur", "Saraidhela", "Jharia"],
    "Jamshedpur": ["Bistupur", "Sakchi", "Mango", "Kadma", "Sonari"],
    "Bhubaneswar": ["Kharavel Nagar", "Sahid Nagar", "Patia", "Chandrasekharpur"],
    "Cuttack": ["Buxi Bazar", "Badambadi", "Link Road", "College Square"],
    "Puri": ["Swargadwar", "Grand Road", "Sea Beach", "Balighai"],
    "Nagaon": ["Ward No 1", "Haiborgaon", "Bamungaon", "Juria"],
    "Barpeta": ["Barpeta Road", "Pathsala", "Sarthebari", "Baghbar"],
    "Sivasagar": ["AT Road", "Gaurisagar", "Nazira", "Amguri"],
    "Dharwad": ["Vidyanagar", "Navoday Nagar", "Tolnur", "Hubli"],
    "Belgaum": ["Tilakwadi", "Camp Area", "Shahu Nagar", "Hindalga"],
    "Mangalore": ["Hampankatta", "Bunts Hostel", "Kadri", "Kankanady"],
    "Aurangabad": ["Town Centre", "Cidco", "Garkheda", "MIDC"],
    "Nashik": ["College Road", "Gangapur Road", "Satpur", "Mumbai Nagar"],
    "Kolhapur": ["Shahupuri", "Rajarampuri", "New Shahupuri", "Station Road"],
    "Solapur": ["Sakhar Peth", "Sidheshwar Peth", "Railway Lines", "Hotgi Road"],
    "Salem": ["Fairlands", "Hasthampatty", "Fort", "Ammapet"],
    "Tirupur": ["Kumaran Road", "Big Bazaar", "Gandhi Nagar", "Kangeyam Road"],
    "Trichy": ["Thillai Nagar", "Cantonment", "Srirangam", "K K Nagar"],
    "Tiruvallur": ["Redhills", "Poonamallee", "Avadi", "Ambattur"],
    "Vellore": ["Officer's Line", "Sathuvachari", "Gandhi Nagar", "Thorapadi"],
    "Tirunelveli": ["Palayamkottai", "Vannarpet", "High Ground", "Melapalayam"],
    "Wayanad": ["Kalpetta", "Mananthavady", "Sulthan Bathery", "Meppadi"],
    "Malappuram": ["Mini Bypass", "Down Hill", "Manjeri", "Tirur"],
    "Thrissur": ["Round", "Swaraj Round", "East Fort", "Vadakkumnathan"],
    "Alappuzha": ["Beach Road", "Iron Bridge", "Mullackal", "Thathampally"],
    "Shimla": ["Mall Road", "Lakkar Bazar", "Sanjauli", "Jakhoo"],
    "Dharamshala": ["McLeod Ganj", "Lower Dharamshala", "Kotwali Bazar", "Naddi"],
    "Gangtok": ["MG Marg", "Lal Bazar", "Tadong", "Deorali"],
    "Imphal": ["Paona Bazar", "Thangal Bazar", "Singjamei", "Uripok"],
    "Kohima": ["Aradurah Hill", "PR Hill", "High School", "New Market"],
    "Aizawl": ["Bara Bazar", "Zarkawt", "Dawrpui", "Thuampui"],
    "Shillong": ["Police Bazar", "Laitumkhrah", "Laban", "Mawlai"],
    "Agartala": ["Battala", "Palace Compound", "GB Road", "Abhoynagar"],
    "Port Blair": ["Aberdeen Bazaar", "Haddo", "Phoenix Bay", "Atlanta Point"],
    "Baksa": ["Mushalpur", "Tamulpur", "Barama", "Tihu"],
    "Chirang": ["Kajalgaon", "Bijni", "Sidli", "Runikhata"],
    "Dhemaji": ["Dhemaji Town", "Jonai", "Silapathar", "Sissiborgaon"],
    "Dhubri": ["Dhubri Town", "Bilasipara", "Gauripur", "South Salmara"],
    "Dima Hasao": ["Haflong", "Maibang", "Mahur", "Umrangso"],
    "Hojai": ["Hojai Town", "Lanka", "Lumding", "Doboka"],
    "Karimganj": ["Karimganj Town", "Badarpur", "Patharkandi", "Ramkrishna Nagar"],
    "Kokrajhar": ["Kokrajhar Town", "Gossaigaon", "Dotma", "Fakirganj"],
    "Lakhimpur": ["North Lakhimpur", "Dhakuakhana", "Bihpuria", "Narayanpur"],
    "Majuli": ["Garamur", "Kamalabari", "Jengraimukh", "Phuloni"],
    "Morigaon": ["Morigaon Town", "Jagiroad", "Laharighat", "Moirabari"],
    "Nalbari": ["Nalbari Town", "Tihu", "Mukalmua", "Barbari"],
    "Udalguri": ["Udalguri Town", "Bhergaon", "Mazbat", "Kalaigaon"],
    "West Karbi Anglong": ["Hamren", "Donka", "Baithalangso", "Lumbajong"],
    "Cachar": ["Silchar Town", "Udharbond", "Sonai", "Lakhipur"],
    "Charaideo": ["Sonari", "Sapekhati", "Mahmora", "Rajgarh"],
    "Darrang": ["Mangaldoi", "Dalgaon", "Kalaigaon", "Sipajhar"],
    "Golaghat": ["Golaghat Town", "Bokakhat", "Sarupathar", "Dergaon"],
    "Hailakandi": ["Hailakandi Town", "Katlicherra", "Lala", "Algapur"],
    "Kamrup": ["Rangia", "Hajo", "Chhaygaon", "Boko"],
    "Karbi Anglong": ["Diphu", "Bokajan", "Howraghat", "Donka"],
    "Sonitpur": ["Tezpur", "Biswanath Chariali", "Rangapara", "Dhekiajuli"],
    "Bongaigaon": ["New Bongaigaon","North Bongaigaon","Mulagaon","Mayapuri","Dalaigaon","Jelkajhar"],
    "Araria": ["Araria Town", "Forbesganj", "Raniganj", "Jokihat"],
    "Arwal": ["Arwal Town", "Kurtha", "Kaler", "Karpi"],
    "Banka": ["Banka Town", "Katoria", "Amarpur", "Barahat"],
    "Begusarai": ["Begusarai Town", "Barauni", "Khudhabandpur", "Teghra"],
    "Bhojpur": ["Ara Town", "Jagdishpur", "Piro", "Shahpur"],
    "Buxar": ["Buxar Town", "Dumraon", "Chausa", "Rajpur"],
    "Darbhanga": ["Darbhanga Town", "Benipur", "Jale", "Kusheshwar Asthan"],
    "East Champaran": ["Motihari", "Dhaka", "Raxaul", "Chakia"],
    "Gopalganj": ["Gopalganj Town", "Barauli", "Kateya", "Sidhwalia"],
    "Jamui": ["Jamui Town", "Jhajha", "Sono", "Barhat"],
    "Jehanabad": ["Jehanabad Town", "Makhdumpur", "Kako", "Ghoshi"],
    "Kaimur": ["Bhabua", "Mohania", "Adhaura", "Bhagwanpur"],
    "Katihar": ["Katihar Town", "Manihari", "Barari", "Kadwa"],
    "Khagaria": ["Khagaria Town", "Parbatta", "Beldaur", "Mansi"],
    "Kishanganj": ["Kishanganj Town", "Bahadurganj", "Dighalbank", "Thakurganj"],
    "Lakhisarai": ["Lakhisarai Town", "Halsi", "Surajgarha", "Ramgarh Chowk"],
    "Madhepura": ["Madhepura Town", "Udakishanganj", "Murliganj", "Singheshwar"],
    "Madhubani": ["Madhubani Town", "Jhanjharpur", "Benipatti", "Jainagar"],
    "Munger": ["Munger Town", "Jamalpur", "Kharagpur", "Tarapur"],
    "Nalanda": ["Bihar Sharif", "Rajgir", "Hilsa", "Islampur"],
    "Nawada": ["Nawada Town", "Warsaliganj", "Rajauli", "Hisua"],
    "Pashchim Champaran": ["Bettiah", "Bagaha", "Ramnagar", "Sikta"],
    "Purba Champaran": ["Motihari", "Dhaka", "Raxaul", "Adapur"],
    "Purnia": ["Purnia Town", "Dhamdaha", "Baisi", "Krityanand Nagar"],
    "Rohtas": ["Sasaram", "Dehri", "Bikramganj", "Nokha"],
    "Saharsa": ["Saharsa Town", "Sonbarsa", "Simri Bakhtiarpur", "Mahishi"],
    "Samastipur": ["Samastipur Town", "Dalsinghsarai", "Rosera", "Patori"],
    "Saran": ["Chapra", "Marhaura", "Sonepur", "Amnour"],
    "Sheikhpura": ["Sheikhpura Town", "Ariari", "Barbigha", "Chewara"],
    "Sheohar": ["Sheohar Town", "Dumri Katsari", "Piprahi", "Tariani Chowk"],
    "Sitamarhi": ["Sitamarhi Town", "Dumra", "Pupri", "Parsauni"],
    "Siwan": ["Siwan Town", "Maharajganj", "Mairwa", "Hussainganj"],
    "Supaul": ["Supaul Town", "Triveniganj", "Nirmali", "Chhatapur"],
    "Vaishali": ["Hajipur", "Mahua", "Lalganj", "Raghopur"],
    "West Champaran": ["Bettiah", "Bagaha", "Narkatiaganj", "Chanpatia"],
    "Aligarh": ["Civil Lines", "University Area", "Ramghat Road", "Dodhpur"],
    "Ambedkar Nagar": ["Akbarpur", "Tanda", "Jalalpur", "Bhiyaon"],
    "Amethi": ["Gauriganj", "Jagdishpur", "Musafirkhana", "Sangrampur"],
    "Amroha": ["Amroha City", "Gajraula", "Hasanpur", "Dhanaura"],
    "Auraiya": ["Auraiya Town", "Bidhuna", "Achchalda", "Dibiyapur"],
    "Ayodhya": ["Ram Janmabhoomi", "Naya Ghat", "Civil Lines", "Goshainganj"],
    "Azamgarh": ["Azamgarh Town", "Mubarakpur", "Lalganj", "Nizamabad"],
    "Baghpat": ["Baghpat Town", "Baraut", "Pilana", "Khekada"],
    "Bahraich": ["Bahraich Town", "Nanpara", "Kaiserganj", "Mahasi"],
    "Ballia": ["Ballia Town", "Rasra", "Bansdih", "Bairiya"],
    "Banda": ["Banda Town", "Atarra", "Naraini", "Baberu"],
    "Barabanki": ["Barabanki Town", "Nawabganj", "Fatehpur", "Haidergarh"],
    "Basti": ["Basti Town", "Harraiya", "Rudhauli", "Kaptanganj"],
    "Bijnor": ["Bijnor Town", "Najibabad", "Chandpur", "Nagina"],
    "Bulandshahr": ["Bulandshahr Town", "Khurja", "Sikandrabad", "Jahangirabad"],
    "Chandauli": ["Chandauli Town", "Mughalsarai", "Sakaldiha", "Chakia"],
    "Chitrakoot": ["Karvi", "Manikpur", "Mau", "Rajapur"],
    "Deoria": ["Deoria Town", "Salempur", "Barhaj", "Pathardeva"],
    "Etah": ["Etah Town", "Kasganj", "Jalesar", "Aliganj"],
    "Etawah": ["Etawah Town", "Bharthana", "Saifai", "Basrehar"],
    "Farrukhabad": ["Farrukhabad Town", "Fatehgarh", "Kamalganj", "Mohammadabad"],
    "Fatehpur": ["Fatehpur Town", "Bindki", "Khaga", "Jahanabad"],
    "Firozabad": ["Firozabad Town", "Shikohabad", "Tundla", "Jasrana"],
    "Gautam Buddha Nagar": ["Noida", "Greater Noida", "Dadri", "Jewar"],
    "Ghaziabad": ["Ghaziabad City", "Indirapuram", "Vasundhara", "Modinagar"],
    "Ghazipur": ["Ghazipur Town", "Zamania", "Saidpur", "Mohammadabad"],
    "Hardoi": ["Hardoi Town", "Shahabad", "Sandila", "Sawayajpur"],
    "Hathras": ["Hathras Town", "Sadabad", "Sikandra Rao", "Sasni"],
    "Jalaun": ["Orai", "Jalaun Town", "Kalpi", "Konch"],
    "Jaunpur": ["Jaunpur Town", "Mariahu", "Shahganj", "Badlapur"],
    "Jhansi": ["Jhansi City", "Mauranipur", "Garautha", "Moth"],
    "Kannauj": ["Kannauj Town", "Tirwa", "Chhibramau", "Talgram"],
    "Kanpur Dehat": ["Akbarpur", "Bhognipur", "Rasulabad", "Derapur"],
    "Kasganj": ["Kasganj Town", "Sahawar", "Sidhpura", "Soron"],
    "Kaushambi": ["Manjhanpur", "Bharwari", "Sirathu", "Chail"],
    "Kushinagar": ["Padrauna", "Kasya", "Tamkuhi Raj", "Khadda"],
    "Lalitpur": ["Lalitpur Town", "Mahroni", "Talbehat", "Bar"],
    "Maharajganj": ["Maharajganj Town", "Nautanwa", "Pharenda", "Nichlaul"],
    "Mahoba": ["Mahoba Town", "Kulpahar", "Charkhari", "Panwari"],
    "Mainpuri": ["Mainpuri Town", "Bhongaon", "Ghiror", "Karhal"],
    "Mathura": ["Mathura City", "Vrindavan", "Govardhan", "Chhata"],
    "Mau": ["Mau Town", "Madhuban", "Mohammadabad", "Ghosi"],
    "Mirzapur": ["Mirzapur Town", "Chunar", "Vindhyachal", "Marihan"],
    "Moradabad": ["Moradabad City", "Sambhal", "Thakurdwara", "Bilari"],
    "Muzaffarnagar": ["Muzaffarnagar Town", "Shamli", "Kairana", "Charthawal"],
    "Pilibhit": ["Pilibhit Town", "Puranpur", "Bisalpur", "Barkhera"],
    "Pratapgarh": ["Pratapgarh Town", "Kunda", "Lalganj", "Patti"],
    "Rae Bareli": ["Rae Bareli Town", "Lalganj", "Salon", "Dalmau"],
    "Rampur": ["Rampur Town", "Milak", "Swar", "Shahabad"],
    "Saharanpur": ["Saharanpur Town", "Deoband", "Nakur", "Gangoh"],
    "Sambhal": ["Sambhal Town", "Chandausi", "Bahjoi", "Gunnaur"],
    "Sant Kabir Nagar": ["Khalilabad", "Mehdawal", "Dhanghata", "Haldi"],
    "Shahjahanpur": ["Shahjahanpur Town", "Tilhar", "Jalalabad", "Powayan"],
    "Shamli": ["Shamli Town", "Kairana", "Thanabhawan", "Un"],
    "Shravasti": ["Bhinga", "Gilaula", "Ikauna", "Jamunaha"],
    "Siddharthnagar": ["Naugarh", "Bansi", "Domariyaganj", "Itwa"],
    "Sitapur": ["Sitapur Town", "Biswan", "Mahmudabad", "Laharpur"],
    "Sonbhadra": ["Robertsganj", "Obra", "Duddhi", "Chopan"],
    "Sultanpur": ["Sultanpur Town", "Kadipur", "Lambhua", "Dostpur"],
    "Unnao": ["Unnao Town", "Purwa", "Hasanganj", "Safipur"],
    "Agar Malwa": ["Agar", "Susner", "Nalkheda", "Barod"],
    "Alirajpur": ["Alirajpur Town", "Jobat", "Bhabra", "Katthiwara"],
    "Anuppur": ["Anuppur Town", "Jaithari", "Kotma", "Pushprajgarh"],
    "Ashoknagar": ["Ashoknagar Town", "Chanderi", "Mungaoli", "Isagarh"],
    "Balaghat": ["Balaghat Town", "Waraseoni", "Katangi", "Khairlanji"],
    "Barwani": ["Barwani Town", "Sendhwa", "Rajpur", "Pansemal"],
    "Betul": ["Betul Town", "Multai", "Bhainsdehi", "Amla"],
    "Bhind": ["Bhind Town", "Gohad", "Lahar", "Mehgaon"],
    "Burhanpur": ["Burhanpur Town", "Nepanagar", "Shahpur", "Khaknar"],
    "Chhatarpur": ["Chhatarpur Town", "Nowgong", "Bijawar", "Rajnagar"],
    "Chhindwara": ["Chhindwara Town", "Parasia", "Sausar", "Pandhurna"],
    "Damoh": ["Damoh Town", "Hata", "Patharia", "Tendukheda"],
    "Datia": ["Datia Town", "Seondha", "Bhander", "Indergarh"],
    "Dewas": ["Dewas Town", "Khategaon", "Bagli", "Tonk Khurd"],
    "Dhar": ["Dhar Town", "Manawar", "Sardarpur", "Kukshi"],
    "Dindori": ["Dindori Town", "Shahpura", "Amarpur", "Karanjia"],
    "Guna": ["Guna Town", "Ashok Nagar", "Raghogarh", "Chachoda"],
    "Harda": ["Harda Town", "Timarni", "Khirkiya", "Rehatgaon"],
    "Hoshangabad": ["Hoshangabad Town", "Itarsi", "Sohagpur", "Pipariya"],
    "Katni": ["Katni Town", "Vijayraghogarh", "Murwara", "Barhi"],
    "Khandwa": ["Khandwa Town", "Pandhana", "Harsud", "Khalwa"],
    "Khargone": ["Khargone Town", "Maheshwar", "Bhikangaon", "Kasrawad"],
    "Mandla": ["Mandla Town", "Nainpur", "Bichhiya", "Niwas"],
    "Mandsaur": ["Mandsaur Town", "Sitamau", "Malhargarh", "Garoth"],
    "Morena": ["Morena Town", "Sabalgarh", "Ambah", "Joura"],
    "Narsinghpur": ["Narsinghpur Town", "Gadarwara", "Kareli", "Gotegaon"],
    "Neemuch": ["Neemuch Town", "Manasa", "Jawad", "Rampura"],
    "Panna": ["Panna Town", "Ajaigarh", "Pawai", "Amanganj"],
    "Rajgarh": ["Rajgarh Town", "Biaora", "Narsingarh", "Khilchipur"],
    "Ratlam": ["Ratlam Town", "Alot", "Jaora", "Sailana"],
    "Rewa": ["Rewa Town", "Sirmour", "Mauganj", "Teonthar"],
    "Sagar": ["Sagar Town", "Khurai", "Rehli", "Bina"],
    "Satna": ["Satna Town", "Maihar", "Nagod", "Rampur Baghelan"],
    "Sehore": ["Sehore Town", "Nasrullaganj", "Budni", "Ashta"],
    "Seoni": ["Seoni Town", "Lakhnadon", "Barghat", "Keolari"],
    "Shahdol": ["Shahdol Town", "Beohari", "Jaisinghnagar", "Burhar"],
    "Shajapur": ["Shajapur Town", "Shujalpur", "Kalapipal", "Moman Badodiya"],
    "Sheopur": ["Sheopur Town", "Vijaypur", "Karahal", "Badoda"],
    "Shivpuri": ["Shivpuri Town", "Kolaras", "Karera", "Pichhore"],
    "Singrauli": ["Waidhan", "Chitrangi", "Deosar", "Singrauli Town"],
    "Tikamgarh": ["Tikamgarh Town", "Jatara", "Niwari", "Palera"],
    "Alwar": ["Alwar City", "Behror", "Tijara", "Rajgarh"],
    "Banswara": ["Banswara Town", "Kushalgarh", "Ghatol", "Bagidora"],
    "Baran": ["Baran Town", "Atru", "Chhabra", "Kishanganj"],
    "Barmer": ["Barmer Town", "Balotra", "Pachpadra", "Siwana"],
    "Bharatpur": ["Bharatpur City", "Bayana", "Kaman", "Deeg"],
    "Bhilwara": ["Bhilwara Town", "Shahpura", "Mandal", "Asind"],
    "Bundi": ["Bundi Town", "Keshoraipatan", "Nainwa", "Hindoli"],
    "Chittorgarh": ["Chittorgarh Town", "Nimbahera", "Begun", "Kapasan"],
    "Churu": ["Churu Town", "Ratangarh", "Sardarshahar", "Taranagar"],
    "Dausa": ["Dausa Town", "Lalsot", "Bandikui", "Baswa"],
    "Dholpur": ["Dholpur Town", "Bari", "Baseri", "Rajakhera"],
    "Dungarpur": ["Dungarpur Town", "Sagwara", "Aspur", "Simalwara"],
    "Hanumangarh": ["Hanumangarh Town", "Nohar", "Pilibanga", "Sangaria"],
    "Jaisalmer": ["Jaisalmer City", "Pokaran", "Sam Sand Dunes", "Ramgarh"],
    "Jalore": ["Jalore Town", "Bhinmal", "Sanchore", "Ahore"],
    "Jhalawar": ["Jhalawar Town", "Khanpur", "Jhalrapatan", "Aklera"],
    "Jhunjhunu": ["Jhunjhunu Town", "Nawalgarh", "Chirawa", "Pilani"],
    "Karauli": ["Karauli Town", "Hindaun", "Todabhim", "Sapotra"],
    "Kota": ["Kota City", "Ramganj Mandi", "Sangod", "Ladpura"],
    "Nagaur": ["Nagaur Town", "Merta City", "Didwana", "Makrana"],
    "Pali": ["Pali Town", "Sojat", "Jaitaran", "Sumerpur"],
    "Rajsamand": ["Kankroli", "Nathdwara", "Rajsamand Town", "Amet"],
    "Sawai Madhopur": ["Sawai Madhopur Town", "Gangapur City", "Bonli", "Malarna Dungar"],
    "Sikar": ["Sikar Town", "Fatehpur", "Ramgarh", "Sri Madhopur"],
    "Sirohi": ["Sirohi Town", "Mount Abu", "Pindwara", "Sheoganj"],
    "Sri Ganganagar": ["Sri Ganganagar Town", "Suratgarh", "Anupgarh", "Raisinghnagar"],
    "Tonk": ["Tonk Town", "Newai", "Uniara", "Deoli"],
    "Ahmednagar": ["Ahmednagar City", "Sangamner", "Shrirampur", "Nevasa"],
    "Akola": ["Akola City", "Balapur", "Akot", "Barshitakli"],
    "Amravati": ["Amravati City", "Chandur Railway", "Morshi", "Dhamangaon"],
    "Beed": ["Beed Town", "Ambejogai", "Georai", "Majalgaon"],
    "Bhandara": ["Bhandara Town", "Tumsar", "Pauni", "Mohadi"],
    "Buldhana": ["Buldhana Town", "Malkapur", "Chikhli", "Khamgaon"],
    "Chandrapur": ["Chandrapur Town", "Ballarpur", "Warora", "Rajura"],
    "Dhule": ["Dhule City", "Sakri", "Sindkheda", "Shirpur"],
    "Gadchiroli": ["Gadchiroli Town", "Aheri", "Dhanora", "Kurkheda"],
    "Gondia": ["Gondia Town", "Tirora", "Goregaon", "Sadak Arjuni"],
    "Hingoli": ["Hingoli Town", "Kalamnuri", "Aundha Nagnath", "Basmath"],
    "Jalgaon": ["Jalgaon City", "Bhusawal", "Jamner", "Amalner"],
    "Jalna": ["Jalna Town", "Bhokardan", "Partur", "Ambad"],
    "Latur": ["Latur City", "Ausa", "Nilanga", "Ahmadpur"],
    "Nanded": ["Nanded City", "Kinwat", "Mukhed", "Deglur"],
    "Nandurbar": ["Nandurbar Town", "Shahada", "Taloda", "Akkalkuwa"],
    "Osmanabad": ["Osmanabad Town", "Tuljapur", "Kalamb", "Bhum"],
    "Palghar": ["Palghar Town", "Vasai", "Virar", "Dahanu"],
    "Parbhani": ["Parbhani Town", "Gangakhed", "Jintur", "Pathri"],
    "Raigad": ["Alibag", "Panvel", "Pen", "Karjat"],
    "Ratnagiri": ["Ratnagiri City", "Chiplun", "Dapoli", "Mandangad"],
    "Sangli": ["Sangli City", "Miraj", "Tasgaon", "Islampur"],
    "Satara": ["Satara City", "Karad", "Wai", "Phaltan"],
    "Sindhudurg": ["Oras", "Malvan", "Kudal", "Sawantwadi"],
    "Thane": ["Thane City", "Kalyan", "Dombivli", "Bhiwandi"],
    "Wardha": ["Wardha Town", "Hinganghat", "Arvi", "Deoli"],
    "Washim": ["Washim Town", "Karanja", "Malegaon", "Risod"],
    "Yavatmal": ["Yavatmal Town", "Pusad", "Darwha", "Wani"]
  };

  function buildGoogleMapsUrl(hospital) {
    if (!hospital || typeof hospital !== 'object') return '#';
    const name = String(hospital.name || hospital.hospital || '').trim();
    const formattedAddress = String(hospital.formatted_address || '').trim();
    const placeId = String(hospital.place_id || '').trim();
    const googleMapsUri = String(hospital.google_maps_uri || '').trim();
    const lat = hospital.latitude != null ? hospital.latitude : (hospital.coordinates && hospital.coordinates.lat);
    const lng = hospital.longitude != null ? hospital.longitude : (hospital.coordinates && hospital.coordinates.lng);

    if (placeId) {
      const q = [name, formattedAddress].filter(Boolean).join(', ') || placeId;
      return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}&query_place_id=${encodeURIComponent(placeId)}`;
    }
    if (googleMapsUri) return googleMapsUri;
    if (lat != null && lng != null) return `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
    return name ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(name)}` : '#';
  }

  function buildDirectionsUrl(hospital) {
    if (!hospital || typeof hospital !== 'object') return '#';
    const name = String(hospital.name || hospital.hospital || '').trim();
    const placeId = String(hospital.place_id || '').trim();
    const lat = hospital.latitude != null ? hospital.latitude : (hospital.coordinates && hospital.coordinates.lat);
    const lng = hospital.longitude != null ? hospital.longitude : (hospital.coordinates && hospital.coordinates.lng);

    if (placeId) {
      return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(name || placeId)}&destination_place_id=${encodeURIComponent(placeId)}&travelmode=driving`;
    }
    if (lat != null && lng != null) return `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}&travelmode=driving`;
    return name ? `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(name)}&travelmode=driving` : '#';
  }

  function loadDistricts() {
    const state = document.getElementById('stateInput').value;
    const districtSelect = document.getElementById('districtInput');
    const customDistrictInput = document.getElementById('customDistrictInput');
    const areaSelect = document.getElementById('areaInput');

    districtSelect.innerHTML = '<option value="">Select District</option>';
    areaSelect.innerHTML = '<option value="">Select Area</option>';
    areaSelect.disabled = true;
    if (customDistrictInput) {
      customDistrictInput.style.display = 'none';
      customDistrictInput.value = '';
    }

    if (state) {
      districtSelect.disabled = false;
      const districts = districtData[state] || [];
      districts.forEach(district => {
        const option = document.createElement('option');
        option.value = district;
        option.textContent = district;
        districtSelect.appendChild(option);
      });
      const customOpt = document.createElement('option');
      customOpt.value = '__custom__';
      customOpt.textContent = 'Other District / Type manually...';
      districtSelect.appendChild(customOpt);
    } else {
      districtSelect.disabled = true;
    }
  }

  function loadAreas() {
    const district = document.getElementById('districtInput').value;
    const areaSelect = document.getElementById('areaInput');
    const customDistrictInput = document.getElementById('customDistrictInput');

    if (customDistrictInput) {
      customDistrictInput.style.display = (district === '__custom__') ? 'block' : 'none';
    }

    areaSelect.innerHTML = '';

    if (district && district !== '__custom__' && Array.isArray(areaData[district]) && areaData[district].length > 0) {
      areaSelect.disabled = false;
      const defaultOpt = document.createElement('option');
      defaultOpt.value = '';
      defaultOpt.textContent = 'Select Area';
      areaSelect.appendChild(defaultOpt);
      areaData[district].forEach(area => {
        const option = document.createElement('option');
        option.value = area;
        option.textContent = area;
        areaSelect.appendChild(option);
      });
      const generalOpt = document.createElement('option');
      generalOpt.value = 'General / Town Center';
      generalOpt.textContent = 'General / Town Center';
      areaSelect.appendChild(generalOpt);
    } else if (district) {
      areaSelect.disabled = false;
      const fallbackArea = district === '__custom__' ? 'Main Town / City Center' : `${district} (Town Center)`;
      const opt = document.createElement('option');
      opt.value = fallbackArea;
      opt.textContent = fallbackArea;
      areaSelect.appendChild(opt);
    } else {
      const opt = document.createElement('option');
      opt.value = '';
      opt.textContent = 'Select Area';
      areaSelect.appendChild(opt);
      areaSelect.disabled = true;
    }
  }

  async function saveUserLocation() {
    const state = document.getElementById('stateInput').value;
    const districtSel = document.getElementById('districtInput').value;
    const customDistrict = (document.getElementById('customDistrictInput')?.value || '').trim();
    const district = districtSel === '__custom__' ? customDistrict : districtSel;
    const areaSel = document.getElementById('areaInput').value;
    const customArea = (document.getElementById('customAreaInput')?.value || '').trim();
    const area = customArea || areaSel || district;

    if (!state || !district) {
      if (typeof global.showAppNotification === 'function') {
        global.showAppNotification('Please select State and District.', 'warning');
      } else {
        alert('❗ Please select State and District!');
      }
      return;
    }

    const locationData = { state, district, area, timestamp: new Date().toISOString() };

    try {
      const response = await fetch(`${getApiBase()}/api/save-user-location`, {
        method: 'POST',
        headers: await getHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(locationData)
      });

      const result = await response.json();
      if (response.ok && result.success) {
        const meta = {
          curated_coverage: result.curated_coverage !== false,
          directory_notice: result.directory_notice || '',
          source: result.source || '',
          resolved_district: result.resolved_district || district
        };
        localStorage.setItem('userLocation', JSON.stringify(locationData));
        localStorage.setItem('nearestHospital', JSON.stringify(result.hospital));
        localStorage.setItem('nearestHospitalMeta', JSON.stringify(meta));
        displaySavedLocation(locationData, result.hospital, meta);

        if (typeof global.showEmergencyModal === 'function') {
          global.showEmergencyModal(
            'success',
            'Location Saved!',
            result.curated_coverage === false
              ? 'Showing live OpenStreetMap / Google Maps hospital links for your area. Curated local directory is expanding to this region soon.'
              : 'Your nearest hospital has been configured successfully. Emergency SOS button is ready to use.'
          );
        }
      } else {
        const msg = 'Failed to find location: ' + (result.message || `HTTP ${response.status}`);
        if (typeof global.showAppNotification === 'function') global.showAppNotification(msg, 'error');
        else alert('❗ ' + msg);
      }
    } catch (error) {
      console.error('Error:', error);
      const errMsg = 'Server error. Please check your connection or use Direct 108 in an emergency.';
      if (typeof global.showAppNotification === 'function') global.showAppNotification(errMsg, 'error');
      else alert(errMsg);
    }
  }

  function displaySavedLocation(location, hospitalData, meta) {
    let effectiveMeta = meta;
    if (!effectiveMeta) {
      try {
        effectiveMeta = JSON.parse(localStorage.getItem('nearestHospitalMeta') || '{}');
      } catch (_) {
        effectiveMeta = {};
      }
    }

    const title = document.getElementById('hospitalSectionTitle');
    if (title) title.style.display = 'none';
    const formEl = document.getElementById('locationForm');
    if (formEl) formEl.style.display = 'none';

    const savedDisplay = document.getElementById('savedLocationDisplay');
    if (!savedDisplay) return;
    savedDisplay.style.display = 'block';

    const hospitals = Array.isArray(hospitalData) ? hospitalData : (hospitalData ? [hospitalData] : []);
    const isNonCurated = effectiveMeta && (
      effectiveMeta.curated_coverage === false ||
      effectiveMeta.source === 'google_maps_fallback' ||
      hospitals.some(h => h && h.coord_source === 'osm_nominatim_fallback')
    );
    const noticeText = (effectiveMeta && effectiveMeta.directory_notice) ||
      'Curated local directory expanding to this region soon — showing live OpenStreetMap / Google Maps hospital links.';

    let html = `
      <div style="background: white; padding: 15px; border-radius: 10px; border: 2px solid #e5e7eb; margin-bottom: 15px;">
        <p style="font-weight: bold; margin-bottom: 10px; color: #2563eb; font-size: 1rem;">
          🏥 Nearest Hospitals (${hospitals.length})
        </p>
        ${location && location.district ? `<p style="font-size:0.8rem;color:#475569;margin:0 0 10px;">📍 ${esc([location.area, location.district, location.state].filter(Boolean).join(', '))}</p>` : ''}
        ${isNonCurated ? `<div style="background:#fef3c7;border-left:4px solid #f59e0b;padding:8px 10px;border-radius:6px;margin-bottom:12px;font-size:0.78rem;color:#92400e;">ℹ️ ${esc(noticeText)}</div>` : ''}
    `;

    hospitals.forEach((hospital, index) => {
      if (!hospital) return;
      const isPrimary = index === 0;
      const bgColor = isPrimary ? '#d1fae5' : '#f9fafb';
      const borderColor = isPrimary ? '#10b981' : '#e5e7eb';
      const mapsLink = safeHttpUrl(hospital.maps_url || buildGoogleMapsUrl(hospital));
      const directionsLink = safeHttpUrl(hospital.directions_url || buildDirectionsUrl(hospital));
      const hasMapTarget = mapsLink && mapsLink !== '#';
      const hospLabel = String(hospital.hospital || hospital.name || 'Hospital');
      const rawPhone = String(hospital.phone || '').trim();
      const telDigits = rawPhone.replace(/[^+\d]/g, '');
      const phoneHtml = rawPhone
        ? (telDigits.length >= 3
            ? `<a href="tel:${encodeURIComponent(telDigits)}" data-nb-dispatch-kind="hospital_call" data-nb-hospital-name="${esc(hospLabel)}" data-nb-dispatch-label="${esc(hospLabel)}" style="color:#2563eb;text-decoration:none;font-weight:600;">${esc(rawPhone)}</a>`
            : esc(rawPhone))
        : 'Not listed — tap Google Maps for latest contact';
      const callButtonHtml = telDigits.length >= 3
        ? `<a href="tel:${encodeURIComponent(telDigits)}" data-nb-dispatch-kind="hospital_call" data-nb-hospital-name="${esc(hospLabel)}" data-nb-dispatch-label="${esc(hospLabel)}" style="display:inline-block;padding:6px 10px;background:#dc2626;color:white;text-decoration:none;border-radius:5px;font-size:0.8rem;font-weight:bold;">📞 Call</a>`
        : '';

      html += `
        <div style="background: ${bgColor}; padding: 12px; border-radius: 8px; border: 2px solid ${borderColor}; margin-bottom: 10px;">
          <div style="display: flex; justify-content: space-between; align-items: start;">
            <div style="flex: 1; min-width: 0;">
              <p style="font-weight: bold; color: #333; font-size: 0.95rem; margin-bottom: 5px;">
                ${index + 1}. ${esc(hospital.hospital || hospital.name || 'Hospital')} ${hospital.is_verified ? '<span style="font-size:0.72rem;background:#dcfce7;color:#166534;padding:2px 6px;border-radius:999px;margin-left:4px;">✓ Verified</span>' : ''}
              </p>
              <p style="font-size: 0.85rem; color: #666; margin: 3px 0;">☎️ ${phoneHtml}</p>
              ${hospital.distance ? `<p style="font-size: 0.85rem; color: #10b981; margin: 3px 0;">🚑 ${esc(hospital.distance)}</p>` : ''}
              ${hospital.address ? `<p style="font-size: 0.78rem; color: #64748b; margin: 3px 0;">📫 ${esc(hospital.address)}</p>` : ''}
              ${(hasMapTarget || callButtonHtml) ? `
                <div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:8px;">
                  ${callButtonHtml}
                  ${hasMapTarget ? `<a href="${mapsLink}" target="_blank" rel="noopener noreferrer" style="display:inline-block;padding:6px 12px;background:#2563eb;color:white;text-decoration:none;border-radius:5px;font-size:0.8rem;font-weight:bold;">📍 Locate in Actual Map</a>
                  <a href="${directionsLink}" target="_blank" rel="noopener noreferrer" style="display:inline-block;padding:6px 10px;background:#0f766e;color:white;text-decoration:none;border-radius:5px;font-size:0.8rem;font-weight:bold;">🧭 Directions</a>` : ''}
                </div>
              ` : ''}
            </div>
            ${isPrimary ? `<div style="background:#10b981;color:white;padding:4px 10px;border-radius:5px;font-size:0.75rem;font-weight:bold;white-space:nowrap;">PRIMARY</div>` : ''}
          </div>
        </div>
      `;
    });

    html += `
      </div>
      <button onclick="editLocation()" style="width:100%;background:#2563eb;color:white;border:none;padding:12px 15px;border-radius:8px;cursor:pointer;font-size:0.95rem;font-weight:bold;">✍️ Edit Location</button>
    `;
    savedDisplay.innerHTML = html;
  }

  function editLocation() {
    const title = document.getElementById('hospitalSectionTitle');
    if (title) title.style.display = 'block';
    const formEl = document.getElementById('locationForm');
    if (formEl) formEl.style.display = 'block';
    const savedEl = document.getElementById('savedLocationDisplay');
    if (savedEl) savedEl.style.display = 'none';
    localStorage.removeItem('userLocation');
    localStorage.removeItem('nearestHospital');
    localStorage.removeItem('nearestHospitalMeta');
  }

  global.districtData = districtData;
  global.areaData = areaData;
  global.buildGoogleMapsUrl = buildGoogleMapsUrl;
  global.buildDirectionsUrl = buildDirectionsUrl;
  global.loadDistricts = loadDistricts;
  global.loadAreas = loadAreas;
  global.saveUserLocation = saveUserLocation;
  global.displaySavedLocation = displaySavedLocation;
  global.editLocation = editLocation;
})(typeof window !== 'undefined' ? window : globalThis);
